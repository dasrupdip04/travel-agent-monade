"""Judge repeatability: score each given call dir twice (same prompt, temperature 0) and print how far the two verdicts differ.
  python -m evals.calibrate_judge runs/<run>/calls/<id> [more call dirs] [--persona-from-id]"""
import asyncio, json, os, sys, yaml
from dotenv import load_dotenv
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__))); sys.path.insert(0, ROOT)
from google import genai
from google.genai import types
from evals import judge as J, metrics as M

def main():
    load_dotenv(os.path.join(ROOT, ".env")); client = genai.Client(api_key=os.environ["GEMINI_API_KEY"], http_options=types.HttpOptions(api_version="v1beta"))
    model = os.environ.get("JUDGE_MODEL") or "gemini-3.8-flash"; rubric = yaml.safe_load(open(os.path.join(ROOT, "evals", "rubric.yaml")))
    bank = {p["id"]: p for p in yaml.safe_load(open(os.path.join(ROOT, "evals", "personas.yaml")))}
    out = []
    import concurrent.futures as cf, time
    ex = cf.ThreadPoolExecutor(8); jobs = {}
    for d in sys.argv[1:]:
        call = json.load(open(os.path.join(d, "call.json"))); met = M.compute(d) if os.path.exists(os.path.join(d, "audio.wav")) else {}
        persona = next((bank[k] for k in bank if f"-{k}-" in call["call_id"]), None)
        t0 = time.time()
        def run(call=call, persona=persona, met=met, t0=t0):
            r = J.judge_call(client, model, call, persona, rubric, met); print(f"  judged {call['call_id']} in {time.time()-t0:.0f}s", flush=True); return r
        jobs[d] = (call, ex.submit(run), ex.submit(run))
    for d, (call, fa, fb) in jobs.items():
        a, b = fa.result(), fb.result()
        dims = sorted(set(a["dimension_scores"]) | set(b["dimension_scores"]))
        diffs = {k: (a["dimension_scores"].get(k), b["dimension_scores"].get(k)) for k in dims}
        absd = [abs(x - y) for x, y in diffs.values() if x is not None and y is not None]
        gate_diff = sorted(set(a["gates_failed"]) ^ set(b["gates_failed"]))
        row = {"call": call["call_id"], "overall": (a["overall"], b["overall"]), "overall_abs_diff": round(abs(a["overall"] - b["overall"]), 2),
               "dims_differing": {k: v for k, v in diffs.items() if v[0] != v[1]}, "n_dims_differing": sum(1 for x in absd if x), "max_dim_diff": max(absd, default=0),
               "gates_failed": (a["gates_failed"], b["gates_failed"]), "gate_disagreement": gate_diff,
               "factual_errors": (len(a["verdict"]["factual_errors"]), len(b["verdict"]["factual_errors"]))}
        out.append(row); print(json.dumps(row, ensure_ascii=False))
        for tag, x in (("a", a), ("b", b)):
            json.dump({"role": "judge", "model": model, "usage": x["usage"]}, open(os.path.join(ROOT, "runs", f"usage_judge_calib_{call['call_id']}_{tag}.json"), "w"))
    json.dump(out, open(os.path.join(ROOT, "runs", "judge_calibration.json"), "w"), indent=1, ensure_ascii=False)
    if out: print(f"\nMEAN |overall diff| = {sum(r['overall_abs_diff'] for r in out)/len(out):.2f}; max dimension diff anywhere = {max(r['max_dim_diff'] for r in out)}; gate disagreements = {sum(1 for r in out if r['gate_disagreement'])}/{len(out)} calls")
main()
