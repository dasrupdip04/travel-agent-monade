"""Run a version against scenarios (scripted + live customers), then judge ALL calls in batched requests, write runs/<run_id>/results.json.
  python -m evals.run_eval --version baseline --split dev [--repeat 1] [--max-calls N] [--estimate-only] [--judge-only RUN_ID]"""
import argparse, asyncio, json, os, subprocess, sys, time, urllib.request
import yaml
from dotenv import load_dotenv
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__))); sys.path.insert(0, ROOT)
from google import genai
from google.genai import types
from evals.sim_caller import run_sim_call
from evals.scripted_caller import run_scripted_call, barge_in_report
from evals import metrics as M, judge as J, codechecks
from agent import quota
from tools.validate_call import validate

def bank():
    b = {}
    for f in ("personas", "scripted"):
        for p in yaml.safe_load(open(os.path.join(ROOT, "evals", f + ".yaml"))): b[p["id"]] = p
    return b

def wait_health(port, timeout=40):
    t = time.time()
    while time.time() - t < timeout:
        try:
            if urllib.request.urlopen(f"http://127.0.0.1:{port}/health", timeout=1).status == 200: return True
        except Exception: time.sleep(0.5)
    return False

def make_client():
    load_dotenv(os.path.join(ROOT, ".env"))
    return genai.Client(api_key=os.environ["GEMINI_API_KEY"], http_options=types.HttpOptions(api_version="v1beta", timeout=420_000))   # a hung request must not hang the loop

def build_result(run_dir, call_id, sc, sim):
    cdir = os.path.join(run_dir, "calls", call_id)
    res = {"call_id": call_id, "scenario": sc["id"], "split": sc["split"], "scripted": bool(sc.get("steps")), "sim_error": (sim or {}).get("info", {}).get("error")}
    if not os.path.exists(os.path.join(cdir, "call.json")): res["error"] = "agent wrote no call log"; return res
    call = json.load(open(os.path.join(cdir, "call.json"))); res["log_problems"] = validate(cdir); res["metrics"] = M.compute(cdir)
    res["codechecks"] = codechecks.check_call(call, sc)
    if sim and sim.get("info", {}).get("injections"): res["barge_in"] = barge_in_report(sim["info"])
    return res

async def one(i, sc, args, port, run_dir, client, base_lead, sem):
    async with sem:
        call_id = f"{os.path.basename(run_dir)}-{sc['id']}-{i}"; lead = {**base_lead, **(sc.get("lead_overrides") or {})}
        print(f"[{time.strftime('%H:%M:%S')}] calling {call_id} ...", flush=True)
        if sc.get("steps"): sim = await run_scripted_call(f"ws://127.0.0.1:{port}/call", call_id, lead, sc, max_s=args.max_call_s)
        else:
            sim = await run_sim_call(f"ws://127.0.0.1:{port}/call", call_id, lead, sc, client, args.sim_model, max_s=args.max_call_s)
            quota.log(args.sim_model, "live_session", "sim_customer", not sim["info"]["error"], sim["info"]["error"] or "")
            json.dump({"role": "sim_caller", "model": sim["model"], "usage": sim["usage"]}, open(os.path.join(run_dir, f"usage_sim_caller_{call_id}.json"), "w"))
        json.dump({k: v for k, v in sim.items() if k != "usage"}, open(os.path.join(run_dir, f"sim_{call_id}.json"), "w"), indent=1, ensure_ascii=False)
        for _ in range(60):
            if os.path.exists(os.path.join(run_dir, "calls", call_id, "call.json")): break
            await asyncio.sleep(0.5)
        await asyncio.sleep(0.3)
        return build_result(run_dir, call_id, sc, sim)

def judge_results(client, models, results, run_dir, b, rubric, batch=7):
    items = []
    for r in results:
        if "metrics" not in r: continue
        call = json.load(open(os.path.join(run_dir, "calls", r["call_id"], "call.json"))); items.append((r["call_id"], call, b[r["scenario"]], r["metrics"]))
    out = J.judge_batch(client, models, items, rubric, batch_size=batch)
    for r in results:
        j = out.get(r["call_id"])
        if not j: continue
        if "error" in j: r["judge_error"] = j["error"]; continue
        code_fail = [k for k, v in r["codechecks"].items() if not v["passed"]] + (["barge_in"] if any(not x["passed"] for x in r.get("barge_in", [])) else [])
        r["judge"] = {k: v for k, v in j.items() if k != "usage"}
        r["judge"]["gates_failed_judge"] = j["gates_failed"]; r["judge"]["gates_failed_code"] = code_fail; r["judge"]["gates_failed"] = sorted(set(j["gates_failed"] + code_fail))
        json.dump({"role": "judge", "model": j["model"], "batch_size": j["batch_size"], "usage": j["usage"]}, open(os.path.join(run_dir, f"usage_judge_{r['call_id']}.json"), "w"))
    return results

def summarize(run_id, version, ids, results, judge_models):
    ok = [r for r in results if r.get("judge")]; withm = [r for r in results if r.get("metrics")]
    mins = [r["metrics"]["cost_per_min_usd"] for r in withm if r["metrics"].get("cost_per_min_usd")]
    lows = [r["metrics"]["cost_per_min_usd_low"] for r in withm if r["metrics"].get("cost_per_min_usd_low")]
    gm = {}
    for r in ok:
        for g in r["judge"]["gates_failed"]: gm[g] = gm.get(g, 0) + 1
    return {"run_id": run_id, "version": version, "scenarios": ids, "judge_models_configured": judge_models, "judged_by": sorted({r["judge"]["model"] for r in ok}), "n_calls": len(results), "n_judged": len(ok),
            "mean_overall": round(sum(r["judge"]["overall"] for r in ok) / len(ok), 2) if ok else None,
            "gate_failures": sum(len(r["judge"]["gates_failed"]) for r in ok), "gate_fail_counts": gm, "calls_with_gate_failure": sum(1 for r in ok if r["judge"]["gates_failed"]),
            "mean_cost_per_min_usd": round(sum(mins) / len(mins), 4) if mins else None, "mean_cost_per_min_usd_low": round(sum(lows) / len(lows), 4) if lows else None,
            "mean_cost_usd": round(sum(r["metrics"]["cost_usd"] or 0 for r in withm) / max(1, len(withm)), 4),
            "response_gap_median_s": (lambda g: sorted(g)[len(g) // 2] if g else None)([r["metrics"]["response_gap_s"]["median"] for r in withm if (r["metrics"].get("response_gap_s") or {}).get("median")]),
            "started": time.strftime("%Y-%m-%d %H:%M:%S")}

async def evaluate(args, version, ids, run_id, client=None, judge=True):
    """Run + judge. Returns (summary, results, run_dir). Used by the optimizer too."""
    client = client or make_client(); b = bank(); rubric = yaml.safe_load(open(os.path.join(ROOT, "evals", "rubric.yaml")))
    base_lead = json.load(open(os.path.join(ROOT, "data", "lead.json")))["lead"]
    run_dir = os.path.join(ROOT, "runs", run_id); os.makedirs(run_dir, exist_ok=True)
    models = [m for m in [os.environ.get("JUDGE_MODEL") or "gemini-3.8-flash", os.environ.get("JUDGE_FALLBACK_MODEL")] if m]
    if getattr(args, "judge_model", None): models = [args.judge_model]
    if args.judge_only: results = [build_result(run_dir, d, b[next(k for k in b if f"-{k}-" in d)], None) for d in sorted(os.listdir(os.path.join(run_dir, "calls")))]
    else:
        env = {**os.environ, "CALLS_DIR": os.path.join(run_dir, "calls"), "AGENT_PORT": str(args.port)}
        srv = subprocess.Popen([sys.executable, "-m", "agent.server", "--version", version, "--port", str(args.port)], cwd=ROOT, env=env, stdout=open(os.path.join(run_dir, "agent_server.log"), "w"), stderr=subprocess.STDOUT)
        try:
            if not wait_health(args.port): raise RuntimeError("agent server did not start; see " + os.path.join(run_dir, "agent_server.log"))
            sem = asyncio.Semaphore(args.parallel)
            results = await asyncio.gather(*[one(r, b[i], args, args.port, run_dir, client, base_lead, sem) for r in range(args.repeat) for i in ids])
        finally:
            srv.terminate()
            try: srv.wait(8)
            except Exception: srv.kill()
        results = list(results)
    if judge and not args.no_judge: results = judge_results(client, models, results, run_dir, b, rubric)
    summary = summarize(run_id, version, ids, results, models)
    json.dump({"summary": summary, "results": results}, open(os.path.join(run_dir, "results.json"), "w"), indent=1, ensure_ascii=False)
    return summary, results, run_dir

def estimate(ids, repeat, max_calls, sim_model):
    b = bank(); jobs = [i for _ in range(repeat) for i in ids]
    if max_calls: jobs = jobs[:max_calls]
    live = sum(1 for i in jobs if not b[i].get("steps"))
    return jobs, f"ESTIMATE: {len(jobs)} calls = {len(jobs)} agent Live sessions + {live} simulated-customer sessions ({sim_model}) + {-(-len(jobs) // 7)} judge request(s)"

async def amain(args):
    load_dotenv(os.path.join(ROOT, ".env")); b = bank()
    args.sim_model = args.sim_model or os.environ.get("SIM_CALLER_MODEL") or "gemini-3.8-live"
    ids = args.scenarios.split(",") if args.scenarios else [k for k in b if b[k]["split"] == args.split]
    jobs, msg = estimate(ids, args.repeat, args.max_calls, args.sim_model); print(msg, flush=True)
    if args.estimate_only: return
    run_id = args.run_id or f"{args.version}-{time.strftime('%m%d-%H%M%S')}"
    ids = list(dict.fromkeys(jobs)) if args.max_calls else ids
    s, _, d = await evaluate(args, args.version, ids, run_id); print(json.dumps(s, indent=1))

if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--version", default="baseline"); ap.add_argument("--scenarios", default=None); ap.add_argument("--split", default="dev")
    ap.add_argument("--parallel", type=int, default=2); ap.add_argument("--repeat", type=int, default=1); ap.add_argument("--port", type=int, default=8791)
    ap.add_argument("--run-id", default=None); ap.add_argument("--judge-model", default=None); ap.add_argument("--sim-model", default=None)
    ap.add_argument("--max-calls", type=int, default=0); ap.add_argument("--estimate-only", action="store_true"); ap.add_argument("--judge-only", action="store_true")
    ap.add_argument("--max-call-s", type=int, default=300); ap.add_argument("--no-judge", action="store_true")
    asyncio.run(amain(ap.parse_args()))
