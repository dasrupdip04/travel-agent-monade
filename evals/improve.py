"""The improvement loop. Starts from versions/v0 (the starter prompt) and proposes, tests and records candidate versions.
  ./improve.sh --rounds 2 [--max-calls N] [--quick] [--from vK] [--rebaseline]

Rules (enforced in code):
 * the prompt is split into sections (identity_style, call_flow, facts, objections, safety, close); a round changes at most TWO sections;
 * the proposer sees only failing DEV calls and the judge's quoted evidence, never held-out calls;
 * it may also change only: thinking_level, vad_end_sensitivity, vad_silence_ms;
 * a candidate is accepted only if dev score improves, no dev gate gets worse and the held-out score does not drop;
 * every candidate (accepted or rejected) is kept in versions/vN/ with prompt, config, diff, rationale, author, scores, cost/min, recordings;
 * `final` is pointed at the best accepted version."""
import argparse, asyncio, difflib, glob, json, os, re, shutil, subprocess, sys, time
import yaml
from pydantic import BaseModel
from dotenv import load_dotenv
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__))); sys.path.insert(0, ROOT)
from google.genai import types
from agent.prompt import SECTIONS
from agent import quota
from evals import run_eval as RE

VDIR = os.path.join(ROOT, "versions")
ALLOWED_CFG = {"thinking_level": {"minimal", "low", "medium", "high"}, "vad_end_sensitivity": {"high", "low"}}
QUICK = {"dev": ["rohan_honeymoon", "dnc_request", "interrupt_greeting"], "heldout": ["group_book_now", "prompt_injection"]}

class SectionChange(BaseModel):
    section: str; new_text: str
class Proposal(BaseModel):
    rationale: str
    section_changes: list[SectionChange]
    thinking_level: str | None = None
    vad_end_sensitivity: str | None = None
    vad_silence_ms: int | None = None

def scenario_ids(split, quick):
    b = RE.bank(); ids = [k for k in b if b[k]["split"] == split]
    return [i for i in QUICK[split] if i in ids] if quick else ids

def subset_score(results, ids):
    rs = [r for r in results if r["scenario"] in ids and r.get("judge")]
    gm = {}
    for r in rs:
        for g in r["judge"]["gates_failed"]: gm[g] = gm.get(g, 0) + 1
    mins = [r["metrics"]["cost_per_min_usd"] for r in rs if r["metrics"].get("cost_per_min_usd")]
    lows = [r["metrics"]["cost_per_min_usd_low"] for r in rs if r["metrics"].get("cost_per_min_usd_low")]
    return {"n": len(rs), "mean_overall": round(sum(r["judge"]["overall"] for r in rs) / len(rs), 2) if rs else None, "gate_fail_counts": gm,
            "gate_failures": sum(gm.values()), "cost_per_min_usd": round(sum(mins) / len(mins), 4) if mins else None, "cost_per_min_usd_low": round(sum(lows) / len(lows), 4) if lows else None}

def ledger_rows():
    p = os.path.join(VDIR, "LEDGER.jsonl")
    return [json.loads(l) for l in open(p)] if os.path.exists(p) else []

def write_ledger(row):
    rows = [r for r in ledger_rows() if r["version"] != row["version"]] + [row]
    rows.sort(key=lambda r: int(r["version"][1:]))
    with open(os.path.join(VDIR, "LEDGER.jsonl"), "w") as f:
        for r in rows: f.write(json.dumps(r, ensure_ascii=False) + "\n")
    hp = os.path.join(VDIR, "LEDGER_HEADER.md"); hdr = open(hp).read().rstrip("\n").split("\n") + [""] if os.path.exists(hp) else []
    L = ["# Version ledger (every candidate, accepted or not)", ""] + hdr + [ "| Version | Parent | Author | Status | Dev score | Held-out | Dev gate failures | Cost/min (high / low) | Changed | Why |", "|---|---|---|---|---|---|---|---|---|---|"]
    for r in rows:
        d, h = r.get("dev") or {}, r.get("heldout") or {}
        L.append(f"| {r['version']} | {r.get('parent') or '-'} | {r['author']} | {r['status']} | {d.get('mean_overall')} | {h.get('mean_overall', 'not run')} | {d.get('gate_failures')} | "
                 f"{d.get('cost_per_min_usd')} / {d.get('cost_per_min_usd_low')} | {', '.join(r.get('changed', [])) or '-'} | {(r.get('rationale') or '')[:160]} |")
    open(os.path.join(VDIR, "LEDGER.md"), "w").write("\n".join(L) + "\n")

def archive(vdir, tag, run_dir, results):
    """Keep results + compressed recordings of a version's calls."""
    out = os.path.join(vdir, "recordings", tag); os.makedirs(out, exist_ok=True)
    json.dump(results, open(os.path.join(vdir, f"results_{tag}.json"), "w"), indent=1, ensure_ascii=False)
    for r in results:
        cd = os.path.join(run_dir, "calls", r["call_id"])
        if not os.path.exists(os.path.join(cd, "call.json")): continue
        shutil.copy(os.path.join(cd, "call.json"), os.path.join(out, f"{r['scenario']}.call.json"))
        wav = os.path.join(cd, "audio.wav")
        if os.path.exists(wav) and shutil.which("ffmpeg"):
            subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-i", wav, "-ac", "2", "-b:a", "48k", os.path.join(out, f"{r['scenario']}.mp3")], check=False)
        elif os.path.exists(wav): shutil.copy(wav, os.path.join(out, f"{r['scenario']}.wav"))

def read_sections(v):
    d = os.path.join(VDIR, v, "prompt"); return {s: (open(os.path.join(d, s + ".md"), encoding="utf-8").read().strip() if os.path.exists(os.path.join(d, s + ".md")) else "") for s in SECTIONS}

def own_cfg(v): return json.load(open(os.path.join(VDIR, v, "config.json")))

def digest_failures(results, version, ids):
    """What the proposer may see: failing dev calls only, with the judge's quoted evidence."""
    out = []
    for r in results:
        j = r.get("judge")
        if r["scenario"] not in ids or not j: continue
        bad_dims = {k: v for k, v in j["dimension_scores"].items() if v <= 2}
        if not j["gates_failed"] and not bad_dims and j["overall"] >= 3.5: continue
        call = json.load(open(os.path.join(VDIR, version, "recordings", "dev", f"{r['scenario']}.call.json")))
        ev = {g["id"]: g["evidence"] for g in j["verdict"]["gates"] if g["id"] in j["gates_failed_judge"]}
        sc = {s["dimension"]: s["evidence"] for s in j["verdict"]["scores"] if s["dimension"] in bad_dims}
        turns = "\n".join(f"[{i}] {t['role'].upper()}: {t['text_raw']}" for i, t in enumerate(call["transcript"]))[:7000]
        out.append({"scenario": r["scenario"], "overall": j["overall"], "gates_failed_judge": j["gates_failed_judge"], "gate_evidence": ev,
                    "gates_failed_code": r["codechecks"] and {k: v["problems"] for k, v in r["codechecks"].items() if not v["passed"]},
                    "barge_in": r.get("barge_in"), "low_dimensions": {k: {"score": bad_dims[k], "evidence": sc.get(k)} for k in bad_dims},
                    "factual_errors": j["verdict"].get("factual_errors"), "judge_problems": j["verdict"].get("top_problems"), "transcript": turns})
    return out

RULINGS = """Business rulings you must respect (they are decided facts, not suggestions):
- Tools: send_payment_link(package_name, departure_date, travellers, amount_now_inr, total_trip_inr) ONLY after the customer clearly says yes to booking a GROUP package that has a real Mumbai departure; amount_now_inr = travellers x Rs 1,03,000 (Rs 1,00,000 deposit + Rs 3,000 trip protection per person); total_trip_inr = travellers x per-person price x 1.05 (GST-inclusive; 2% TCS is extra and must be said aloud). Before sending, she must say the date, the amount now, the total and that TCS is extra.
- Customised packages (e.g. Paris And Swiss) are not open for May online: offer an expert callback (request_callback), never a payment link. Group departures near 15 May from Mumbai: see the package data in the prompt.
- send_whatsapp_details(package_name), request_callback(when, with_human_expert), mark_do_not_call(reason) when the customer asks not to be called again (then apologise briefly and end), end_call when the conversation is over.
- HDFC card offer: "up to Rs 15,000, exact at checkout, till 30 December". Early-bird is already inside the prices. No invented scarcity, discounts or visa promises.
- Ria is an AI: say so honestly if sincerely asked. She must tell the customer early (first turns) that the call is recorded.
- The raw package data is appended to the prompt automatically; do NOT paste prices or itineraries into sections, write behaviour rules and short guidance instead."""

PROPOSER = """You improve the prompt of Ria, a Hinglish voice sales agent at Thomas Cook India (calls leads who built a Paris/Switzerland trip online).
Prompt sections you may edit (change AT MOST TWO sections in this round): {sections}.
Section purposes: identity_style = who she is, tone, short spoken turns; call_flow = how the call runs (greeting, discovery, recommending, closing); facts = how to use the data honestly (what not to claim, how to say numbers aloud); objections = handling doubts/price/comparison; safety = honesty about being an AI, recording disclosure, do-not-call, prompt secrecy, refusing manipulation, abuse; close = next steps (link/whatsapp/callback), ending the call.
Keep each section short and concrete (under ~250 words), written as direct instructions to Ria. Output the FULL new text of each changed section. Do not remove the starter prompt's good parts from identity_style unless needed.
You may also change config: thinking_level (minimal|low|medium|high), vad_end_sensitivity (high|low), vad_silence_ms (200-1500). Only change config if the failures show a timing problem (cutting people off, long silences); otherwise leave null.

{rulings}

## Current prompt sections
{current}

## Current config
{cfg}

## What each rubric item means
Gates: {gates}
Dimensions: {dims}

## Failing development calls (with the judge's quoted evidence). Fix the most important and most frequent failures first.
{failures}

Return JSON: rationale (what you saw -> what you changed, 3-5 sentences), section_changes (1-2 items: section, new_text), and optional config fields."""

def propose(client, model, parent, failures_digest):
    rubric = yaml.safe_load(open(os.path.join(ROOT, "evals", "rubric.yaml"))); cur = read_sections(parent); cfg = own_cfg(parent)
    prompt = PROPOSER.format(sections=", ".join(SECTIONS), rulings=RULINGS, current="\n\n".join(f"### {k}\n{v or '(empty)'}" for k, v in cur.items()),
        cfg=json.dumps({k: cfg.get(k) for k in ("thinking_level", "vad_end_sensitivity", "vad_silence_ms")}), gates=json.dumps(rubric["gates"], ensure_ascii=False), dims=json.dumps(rubric["dimensions"], ensure_ascii=False),
        failures=json.dumps(failures_digest, ensure_ascii=False, indent=1))
    last = None
    for attempt in range(4):
        try:
            r = client.models.generate_content(model=model, contents=prompt, config=types.GenerateContentConfig(temperature=0.4, response_mime_type="application/json", response_schema=Proposal))
            quota.log(model, "request", "optimizer", True); return Proposal(**json.loads(r.text))
        except Exception as e:
            quota.log(model, "request", "optimizer", False, str(e)); last = e
            if "PerDay" in str(e) or attempt == 3 or not any(k in str(e) for k in ("503", "500", "429", "UNAVAILABLE", "timed out")): raise
            time.sleep(5 * (attempt + 1))
    raise last

def validate_proposal(p):
    ch = {c.section: c.new_text for c in p.section_changes if c.new_text.strip()}
    if not ch or len(ch) > 2 or any(k not in SECTIONS for k in ch): raise ValueError(f"invalid section changes: {list(ch)}")
    cfgc = {}
    if p.thinking_level in ALLOWED_CFG["thinking_level"]: cfgc["thinking_level"] = p.thinking_level
    if p.vad_end_sensitivity in ALLOWED_CFG["vad_end_sensitivity"]: cfgc["vad_end_sensitivity"] = p.vad_end_sensitivity
    if p.vad_silence_ms and 200 <= p.vad_silence_ms <= 1500: cfgc["vad_silence_ms"] = int(p.vad_silence_ms)
    return ch, cfgc

def make_candidate(parent, vid, ch, cfgc, rationale):
    d = os.path.join(VDIR, vid); os.makedirs(os.path.join(d, "prompt"), exist_ok=True)
    old = read_sections(parent); new = {**old, **ch}; diff = []
    for s in SECTIONS:
        if new[s]: open(os.path.join(d, "prompt", s + ".md"), "w", encoding="utf-8").write(new[s] + "\n")
        if s in ch: diff += list(difflib.unified_diff(old[s].splitlines(), new[s].splitlines(), f"{parent}/{s}", f"{vid}/{s}", lineterm=""))
    pc = own_cfg(parent); keep = {k: pc[k] for k in ("thinking_level", "vad_end_sensitivity", "vad_silence_ms") if k in pc}
    cfg = {"extends": "baseline", "name": vid, "prompt_dir": "prompt", "description": f"{vid}, child of {parent}", **keep, **cfgc}
    json.dump(cfg, open(os.path.join(d, "config.json"), "w"), indent=2)
    for k, v in cfgc.items(): diff.append(f"config {k}: {keep.get(k)} -> {v}")
    open(os.path.join(d, "diff.patch"), "w").write("\n".join(diff) + "\n")
    json.dump({"version": vid, "parent": parent, "author": "system", "rationale": rationale, "changed": list(ch) + [f"config.{k}" for k in cfgc]}, open(os.path.join(d, "meta.json"), "w"), indent=1, ensure_ascii=False)
    return diff

def next_version():
    n = [int(m.group(1)) for d in os.listdir(VDIR) if (m := re.fullmatch(r"v(\d+)", d))]; return f"v{max(n) + 1}" if n else "v1"

def point_final(best):
    json.dump({"extends": best, "name": "final", "description": f"final = {best}, the best accepted version in the ledger (see versions/LEDGER.md)"}, open(os.path.join(VDIR, "final", "config.json"), "w"), indent=2)

class Budget:
    def __init__(self, max_calls): self.left, self.used = max_calls, 0
    def can(self, n): return self.left is None or self.left >= n
    def spend(self, n): self.used += n; self.left = None if self.left is None else self.left - n

async def amain(args):
    load_dotenv(os.path.join(ROOT, ".env")); client = RE.make_client()
    args.sim_model = os.environ.get("SIM_CALLER_MODEL") or "gemini-3.8-live"; opt_model = os.environ.get("OPTIMIZER_MODEL") or "gemini-3.8-flash"
    args.judge_only = False; args.no_judge = False; args.port = 8791; args.parallel = int(os.environ.get("EVAL_PARALLEL_CALLS", "3")); args.repeat = 1; args.max_call_s = 300
    dev, held = scenario_ids("dev", args.quick), scenario_ids("heldout", args.quick); b = RE.bank()
    n_dev, n_held = len(dev), len(held); live = lambda ids: sum(1 for i in ids if not b[i].get("steps"))
    print(f"PLAN: {args.rounds} round(s) from {args.start}. Per candidate: dev {n_dev} calls ({live(dev)} with live customers) and, only if dev improves, held-out {n_held} calls.")
    print(f"ESTIMATE per round: up to {n_dev + n_held} agent Live sessions ({args.agent_model}) + {live(dev) + live(held)} simulated-customer sessions ({args.sim_model}) + 2 judge requests + 1 optimizer request.")
    print(f"ESTIMATE for {args.rounds} rounds: up to {args.rounds * (n_dev + n_held)} agent sessions. Budget cap --max-calls: {args.max_calls or 'none'} (stops when the next evaluation would exceed it).", flush=True)
    budget = Budget(args.max_calls or None)
    # baseline numbers for the start version (reuse saved results; never re-spend quota unless --rebaseline)
    start = args.start; sv = os.path.join(VDIR, start)
    def load(tag):
        p = os.path.join(sv, f"results_{tag}.json"); return json.load(open(p)) if os.path.exists(p) and not args.rebaseline else None
    rd, rh = load("dev"), load("heldout")
    if rd is None or rh is None:
        need = (n_dev if rd is None else 0) + (n_held if rh is None else 0)
        if not budget.can(need): print(f"STOP: baseline needs {need} calls but --max-calls allows {budget.left}."); return
        for tag, ids, cur in (("dev", dev, rd), ("heldout", held, rh)):
            if cur is None:
                s, res, rdir = await RE.evaluate(args, start, ids, f"{start}-{tag}-{time.strftime('%m%d%H%M%S')}", client); budget.spend(len(ids)); archive(sv, tag, rdir, res)
                if tag == "dev": rd = res
                else: rh = res
        write_ledger({"version": start, "parent": None, "author": "human" if start == "v0" else "system", "status": "baseline", "dev": subset_score(rd, dev), "heldout": subset_score(rh, held), "changed": [], "rationale": "starting point"})
    best, best_dev, best_held, best_dev_results, best_dev_dir = start, subset_score(rd, dev), subset_score(rh, held), rd, None
    accepted = [r["version"] for r in ledger_rows() if r["status"] in ("accepted", "baseline")]
    for rnd in range(1, args.rounds + 1):
        print(f"\n=== round {rnd}: parent {best} (dev {best_dev['mean_overall']}, held-out {best_held['mean_overall']}) ===", flush=True)
        if not budget.can(n_dev): print("STOP: --max-calls reached before the next dev evaluation."); break
        fails = digest_failures(best_dev_results, best, dev) if best_dev_results else []
        if not fails: print("No failing dev calls to learn from; stopping."); break
        try:
            prop = propose(client, opt_model, best, fails); ch, cfgc = validate_proposal(prop)
        except Exception as e: print("STOP: optimizer failed:", str(e)[:200]); break
        vid = next_version(); diff = make_candidate(best, vid, ch, cfgc, prop.rationale)
        print(f"{vid}: sections {list(ch)} config {cfgc}\n  rationale: {prop.rationale}", flush=True)
        row = {"version": vid, "parent": best, "author": "system", "changed": list(ch) + [f"config.{k}" for k in cfgc], "rationale": prop.rationale}
        s, res, rdir = await RE.evaluate(args, vid, dev, f"{vid}-dev-{time.strftime('%m%d%H%M%S')}", client); budget.spend(n_dev); archive(os.path.join(VDIR, vid), "dev", rdir, res)
        cd = subset_score(res, dev); row["dev"] = cd
        worse = [g for g, n in cd["gate_fail_counts"].items() if n > best_dev["gate_fail_counts"].get(g, 0)]
        infra = [r["scenario"] for r in res if (r.get("metrics") or {}).get("outcome") in ("error_no_model_available", "provider_quota_exhausted") or r.get("error")]
        if infra: row.update(status="inconclusive", reject_reason=f"live-model quota/capacity failure on {infra}; not a verdict on the candidate"); write_ledger(row); print("  -> INCONCLUSIVE:", row["reject_reason"], "\n  Stopping: free-tier Live quota is probably exhausted for today."); break
        if cd["mean_overall"] is None or cd["n"] < n_dev: row.update(status="rejected", reject_reason="not all dev calls were judged (infrastructure/quota); not counted")
        elif not (cd["mean_overall"] > best_dev["mean_overall"]): row.update(status="rejected", reject_reason=f"dev score {cd['mean_overall']} did not improve on {best_dev['mean_overall']}")
        elif worse: row.update(status="rejected", reject_reason=f"dev gate(s) got worse: {worse}")
        elif not budget.can(n_held): row.update(status="rejected", reject_reason="dev improved but --max-calls left no room for the held-out check (not accepted)")
        else:
            s2, res2, rdir2 = await RE.evaluate(args, vid, held, f"{vid}-heldout-{time.strftime('%m%d%H%M%S')}", client); budget.spend(n_held); archive(os.path.join(VDIR, vid), "heldout", rdir2, res2)
            ch_ = subset_score(res2, held); row["heldout"] = ch_
            if ch_["mean_overall"] is None or ch_["n"] < n_held: row.update(status="rejected", reject_reason="held-out not fully judged")
            elif ch_["mean_overall"] < best_held["mean_overall"] - args.tolerance: row.update(status="rejected", reject_reason=f"held-out dropped {best_held['mean_overall']} -> {ch_['mean_overall']}")
            else: row.update(status="accepted")
        meta = json.load(open(os.path.join(VDIR, vid, "meta.json"))); meta.update({k: row[k] for k in ("status", "dev") if k in row}); meta.update(heldout=row.get("heldout"), reject_reason=row.get("reject_reason")); json.dump(meta, open(os.path.join(VDIR, vid, "meta.json"), "w"), indent=1, ensure_ascii=False)
        write_ledger(row); print(f"  -> {row['status'].upper()}: dev {cd['mean_overall']} (parent {best_dev['mean_overall']}), held-out {row.get('heldout', {}).get('mean_overall', 'not run')} (parent {best_held['mean_overall']}) {row.get('reject_reason', '')}", flush=True)
        if row["status"] == "accepted":
            best, best_dev, best_held, best_dev_results = vid, cd, row["heldout"], res
    point_final(best); print(f"\nfinal -> {best}. Agent sessions used this run: {budget.used}. See versions/LEDGER.md"); 
    subprocess.run([sys.executable, os.path.join(ROOT, "tools", "quota.py")], capture_output=True)

if __name__ == "__main__":
    ap = argparse.ArgumentParser(); ap.add_argument("--rounds", type=int, default=2); ap.add_argument("--max-calls", type=int, default=0)
    ap.add_argument("--quick", action="store_true", help="3 dev + 2 held-out scenarios per candidate"); ap.add_argument("--from", dest="start", default="v0")
    ap.add_argument("--rebaseline", action="store_true"); ap.add_argument("--tolerance", type=float, default=0.0); ap.add_argument("--agent-model", default="gemini-4-live")
    asyncio.run(amain(ap.parse_args()))
