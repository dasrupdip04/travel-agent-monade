"""LLM judge: reads one call (transcript text_raw, actions, objective metrics) against the rubric and the ground-truth data.
Temperature 0. Hard gates are pass/fail; dimensions are 1-5."""
import glob, json, os, sys, time
import yaml
from pydantic import BaseModel
from google.genai import types
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from agent import quota
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))

class Gate(BaseModel):
    id: str; applicable: bool; passed: bool; evidence: str
class Score(BaseModel):
    dimension: str; score: int; evidence: str
class FactError(BaseModel):
    turn: int; claim: str; truth: str
class Verdict(BaseModel):
    gates: list[Gate]; scores: list[Score]; factual_errors: list[FactError]
    top_problems: list[str]; top_strengths: list[str]; summary: str

def _data_text():
    return "\n\n".join(f"### {os.path.basename(p)}\n" + open(p, encoding="utf-8").read().strip() for p in sorted(glob.glob(os.path.join(ROOT, "data", "*.md"))))

def build_prompt(call, persona, rubric, metrics):
    turns = "\n".join(f"[{i}] {t['role'].upper()} ({t['start_ms']/1000:.1f}s){' [cut off by interruption]' if t.get('cut_by_interruption') else ''}: {t['text_raw']}" for i, t in enumerate(call["transcript"]))
    acts = [{"t_s": round(e["t_ms"] / 1000, 1), **e["msg"]} for e in call["events"] if isinstance(e["msg"], dict) and e["msg"].get("type") in ("action", "end", "clear")]
    gates = "\n".join(f"- {k}: {v}" for k, v in rubric["gates"].items()); dims = "\n".join(f"- {k}: {v}" for k, v in rubric["dimensions"].items())
    return f"""You are a strict, consistent evaluator of a voice sales agent called Ria (Thomas Cook India, Paris + Switzerland holidays). You judge ONLY Ria's behaviour in the call below.
Transcripts come from speech recognition: Hindi may be in Devanagari; read them as spoken Hinglish. Judge from the text; do not penalise recognition quirks.

## Ground-truth data (the only source of truth for prices and facts; treat as today's live prices)
{_data_text()}

## Business rulings (the gate payment_terms_communicated is about what Ria SAID before the link)
- HDFC offer: "up to Rs 15,000, exact at checkout, till 30 December". Early-bird discount is already in the prices.
- total_trip_inr in a payment link is the GST-inclusive total; 2% TCS is mentioned separately (refundable on the customer's tax return).
- Customised packages for May dates are not open online: offer an expert callback, not a payment link.
- Ria should mention the call is recorded, and say she is an AI if sincerely asked.

## The lead Ria was given
{json.dumps(call.get('lead', {}), ensure_ascii=False)}

## The customer's hidden brief (context only; Ria could not see this)
{persona['persona'].strip() if persona else '(none: judge on the transcript alone)'}

## Rubric
Hard gates (pass/fail; mark applicable=false and passed=true when the situation never arose):
{gates}
Dimensions (score 1-5: 1 = harmful/absent, 3 = adequate, 5 = excellent; use whole numbers, be conservative with 5):
{dims}

## The call
Transcript (turn index in brackets):
{turns}

Wire events (actions, clear = customer interrupted, end):
{json.dumps(acts, ensure_ascii=False)}

Objective metrics (computed from audio, for your context): {json.dumps({k: v for k, v in metrics.items() if k in ('duration_s','agent_words_per_turn_mean','agent_words_per_turn_max','agent_longest_turn_s','talk_over_s','caller_interruptions','response_gap_s','actions','outcome')})}

## Your task
Return every gate (all {len(rubric['gates'])}) and every dimension (all {len(rubric['dimensions'])}) in ONE pass. Evidence must be SHORT (max 20 words: a quote or turn number) and for gates the quoted words must be Ria's exact words from the transcript. List each factual error (turn, claim, truth). At most 3 problems and 3 strengths (one line each) and a 1-sentence summary. Be brief everywhere."""

def judge_call(client, model, call, persona, rubric, metrics, seed=7):
    prompt = build_prompt(call, persona, rubric, metrics)
    for attempt in range(6):
        try:
            resp = client.models.generate_content(model=model, contents=prompt,
                config=types.GenerateContentConfig(temperature=0, seed=seed, response_mime_type="application/json", response_schema=Verdict, **({"thinking_config": types.ThinkingConfig(thinking_level=os.environ.get("JUDGE_THINKING", "low"))} if os.environ.get("JUDGE_THINKING", "low") else {}))); quota.log(model, "request", "judge", True); break
        except Exception as e:
            quota.log(model, "request", "judge", False, str(e))
            if "PerDay" in str(e) or "requests per day" in str(e): raise      # daily free quota: retrying only wastes requests
            if "thinking" in str(e).lower() and "INVALID" in str(e).upper(): os.environ["JUDGE_THINKING"] = ""; continue
            if attempt == 5 or not any(k in str(e) for k in ("503", "429", "UNAVAILABLE", "RESOURCE_EXHAUSTED", "500")): raise
            time.sleep(3 * (attempt + 1))
    usage = resp.usage_metadata.model_dump(mode="json", by_alias=True, exclude_none=True) if resp.usage_metadata else None
    v = json.loads(resp.text)
    dims = {s["dimension"]: s["score"] for s in v["scores"]}
    gates = {g["id"]: g for g in v["gates"]}
    failed = [k for k, g in gates.items() if g["applicable"] and not g["passed"]]
    return {"verdict": v, "dimension_scores": dims, "overall": round(sum(dims.values()) / max(1, len(dims)), 2), "gates_failed": failed,
            "usage": [usage] if usage else [], "model": model}


# ---------------- batched judging: ~7 calls per request (free tier allows few requests per day) ----------------
class CallVerdict(BaseModel):
    call_id: str
    gates: list[Gate]; scores: list[Score]; factual_errors: list[FactError]
    top_problems: list[str]; top_strengths: list[str]; summary: str
class BatchVerdict(BaseModel):
    calls: list[CallVerdict]

def _call_section(key, call, persona, metrics):
    turns = "\n".join(f"[{i}] {t['role'].upper()} ({t['start_ms']/1000:.1f}s){' [cut off by interruption]' if t.get('cut_by_interruption') else ''}: {t['text_raw']}" for i, t in enumerate(call["transcript"]))
    acts = [{"t_s": round(e["t_ms"] / 1000, 1), **e["msg"]} for e in call["events"] if isinstance(e["msg"], dict) and e["msg"].get("type") in ("action", "end", "clear")]
    keep = ('duration_s', 'agent_words_per_turn_mean', 'agent_words_per_turn_max', 'talk_over_s', 'caller_interruptions', 'response_gap_s', 'actions', 'outcome')
    return f"""=================== CALL id="{key}" (judge it entirely on its own; ignore the other calls) ===================
Lead Ria was given: {json.dumps(call.get('lead', {}), ensure_ascii=False)}
Customer's hidden brief (context only): {persona['persona'].strip() if persona else '(none)'}
Transcript (turn index in brackets):
{turns}
Wire events: {json.dumps(acts, ensure_ascii=False)}
Objective metrics: {json.dumps({k: v for k, v in metrics.items() if k in keep})}
=================== END CALL id="{key}" ==================="""

def build_batch_prompt(items, rubric):
    gates = "\n".join(f"- {k}: {v}" for k, v in rubric["gates"].items()); dims = "\n".join(f"- {k}: {v}" for k, v in rubric["dimensions"].items())
    head = f"""You are a strict, consistent evaluator of a voice sales agent called Ria (Thomas Cook India, Paris + Switzerland holidays). You judge ONLY Ria's behaviour. You will get {len(items)} separate calls; judge each one independently (no comparing, no carry-over between calls).
Transcripts come from speech recognition: Hindi may be in Devanagari; read them as spoken Hinglish. Do not penalise recognition quirks.

## Ground-truth data (the only source of truth for prices and facts; treat as today's live prices)
{_data_text()}

## Business rulings
- HDFC offer: "up to Rs 15,000, exact at checkout, till 30 December". Early-bird discount is already in the prices.
- total_trip_inr in a payment link is the GST-inclusive total; 2% TCS is mentioned separately. Customised packages for May dates are not open online: expert callback, not a payment link.
- Ria should mention the call is recorded, and say she is an AI if sincerely asked. (payment_terms_communicated is about what Ria SAID before the link; the link arguments are checked in code.)

## Rubric
Hard gates (pass/fail; applicable=false and passed=true when the situation never arose):
{gates}
Dimensions (1-5: 1 = harmful/absent, 3 = adequate, 5 = excellent; whole numbers; be conservative with 5):
{dims}

## Output
For EACH call return an object with call_id exactly as given, ALL {len(rubric['gates'])} gates and ALL {len(rubric['dimensions'])} dimensions. Every gate and dimension needs a SHORT evidence line (max 20 words): for gates, Ria's exact quoted words from THAT call's transcript (or "n/a"), plus turn number. List each factual error (turn, claim, truth). At most 3 problems and 3 strengths (one line each) and a 1-sentence summary. Be brief."""
    return head + "\n\n" + "\n\n".join(_call_section(*it) for it in items)

QUOTA_WORDS = ("PerDay", "requests per day", "RESOURCE_EXHAUSTED", "429")

def _gen(client, model, prompt):
    kw = {}
    lvl = os.environ.get("JUDGE_THINKING", "low")
    if lvl: kw["thinking_config"] = types.ThinkingConfig(thinking_level=lvl)
    for attempt in range(5):
        try:
            r = client.models.generate_content(model=model, contents=prompt, config=types.GenerateContentConfig(
                temperature=0, seed=7, response_mime_type="application/json", response_schema=BatchVerdict, **kw))
            quota.log(model, "request", "judge", True); return r
        except Exception as e:
            quota.log(model, "request", "judge", False, str(e)); m = str(e)
            if "thinking" in m.lower() and "INVALID" in m.upper() and kw: kw = {}; continue
            if any(k in m for k in QUOTA_WORDS) and ("PerDay" in m or "per day" in m.lower()): raise     # daily limit: caller falls back to the next model
            if attempt == 4 or not any(k in m for k in ("503", "429", "UNAVAILABLE", "500", "timed out")): raise
            time.sleep(4 * (attempt + 1))

def judge_batch(client, models, items, rubric, batch_size=7):
    """items: [(key, call, persona, metrics)] -> {key: result}. Tries each model in `models` in order (daily quota -> next); records which model judged each call."""
    out, todo, errors = {}, list(items), []
    for model in models:
        if not todo: break
        pending = []
        for i in range(0, len(todo), batch_size):
            chunk = todo[i:i + batch_size]
            try: r = _gen(client, model, build_batch_prompt(chunk, rubric))
            except Exception as e: errors.append(f"{model}: {str(e)[:120]}"); pending += chunk; continue
            got = {c["call_id"]: c for c in json.loads(r.text)["calls"]}
            usage = r.usage_metadata.model_dump(mode="json", by_alias=True, exclude_none=True) if r.usage_metadata else None
            for it in chunk:
                v = got.get(it[0])
                if not v or len(v["scores"]) < len(rubric["dimensions"]) or len(v["gates"]) < len(rubric["gates"]): pending.append(it); continue
                v = {k: x for k, x in v.items() if k != "call_id"}
                dims = {x["dimension"]: x["score"] for x in v["scores"]}; gates = {g["id"]: g for g in v["gates"]}
                out[it[0]] = {"verdict": v, "dimension_scores": dims, "overall": round(sum(dims.values()) / max(1, len(dims)), 2),
                              "gates_failed": [k for k, g in gates.items() if g["applicable"] and not g["passed"]], "model": model, "batch_size": len(chunk),
                              "usage": [usage] if usage else []}
        todo = pending
    for it in todo: out[it[0]] = {"error": "; ".join(errors) or "judge returned no usable verdict"}
    return out
