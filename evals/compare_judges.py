"""Does the cheap batch judge (flash-lite) agree with the earlier one-call-at-a-time gemini-3.8-flash verdicts? One batched request, no Live sessions.
  python -m evals.compare_judges [--model gemini-3.5-flash-lite]"""
import json, os, sys, yaml, argparse
from dotenv import load_dotenv
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__))); sys.path.insert(0, ROOT)
from google import genai
from google.genai import types
from evals import judge as J, metrics as M
ap = argparse.ArgumentParser(); ap.add_argument("--model", default="gemini-3.5-flash-lite"); a = ap.parse_args()
load_dotenv(os.path.join(ROOT, ".env")); client = genai.Client(api_key=os.environ["GEMINI_API_KEY"], http_options=types.HttpOptions(api_version="v1beta"))
rubric = yaml.safe_load(open(os.path.join(ROOT, "evals", "rubric.yaml"))); bank = {p["id"]: p for p in yaml.safe_load(open(os.path.join(ROOT, "evals", "personas.yaml")))}
ref = {r["call"]: r for r in json.load(open(os.path.join(ROOT, "runs", "judge_calibration.json")))}      # earlier 3.8-flash, one call per request, scored twice
OLD2NEW = {"payment_args_correct": "payment_terms_communicated"}                                           # the old gate mixed args + communication; compare against the communication half
items = []
for cid in ref:
    run = cid.rsplit("-", 2)[0] if False else cid.split("-rohan")[0].split("-skeptical")[0]
    d = os.path.join(ROOT, "runs", run, "calls", cid); call = json.load(open(os.path.join(d, "call.json")))
    items.append((cid, call, next((bank[k] for k in bank if f"-{k}-" in cid), None), M.compute(d)))
res = J.judge_batch(client, [a.model], items, rubric, batch_size=7)
rows = []
for cid, r in res.items():
    if "error" in r: print(cid, "ERROR", r["error"]); continue
    old_g = {OLD2NEW.get(g, g) for g in ref[cid]["gates_failed"][0]}; new_g = set(r["gates_failed"])
    rows.append({"call": cid, "overall_old": ref[cid]["overall"][0], "overall_new": r["overall"], "old_gates_failed": sorted(old_g), "new_gates_failed": sorted(new_g), "gate_agree": old_g == new_g})
    print(json.dumps(rows[-1]))
json.dump(rows, open(os.path.join(ROOT, "runs", "judge_compare.json"), "w"), indent=1)
print("gate verdicts agree on", sum(r["gate_agree"] for r in rows), "of", len(rows), "| mean |overall diff| =", round(sum(abs(r["overall_old"] - r["overall_new"]) for r in rows) / max(1, len(rows)), 2))
