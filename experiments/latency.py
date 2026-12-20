"""Latency experiment: same scripted 3-line call against variants of the baseline; reports Ria's response gap (caller stops -> Ria starts) and time to first greeting.
Variants change ONE thing each. One Live session per variant on gemini-4-live. Usage: python experiments/latency.py a b c d"""
import asyncio, json, os, subprocess, sys, time, glob
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__))); sys.path.insert(0, ROOT)
from evals.scripted_caller import run_scripted_call
from evals import metrics as M
import yaml
V = {"a_default": {}, "b_think_low": {"thinking_level": "low"}, "c_vad_fast": {"vad_end_sensitivity": "high", "vad_silence_ms": 300},
     "d_small_prompt": {"data_in_prompt": "none"}}
SC = {"id": "interrupt_midpitch", "steps": [{"mode": "after_agent"}, {"mode": "after_agent"}, {"mode": "after_agent"}], "final_wait_s": 3}
async def main(names):
    sc = [s for s in yaml.safe_load(open(os.path.join(ROOT, "evals", "scripted.yaml"))) if s["id"] == "interrupt_midpitch"][0]
    sc = {**sc, "steps": [{**s, "mode": "after_agent"} for s in sc["steps"][:3]], "final_wait_s": 2}
    lead = json.load(open(os.path.join(ROOT, "data", "lead.json")))["lead"]; out = {}
    for n in names:
        d = os.path.join(ROOT, "versions", "_lat_" + n); os.makedirs(d, exist_ok=True)
        json.dump({"extends": "baseline", "name": "_lat_" + n, **V[n]}, open(os.path.join(d, "config.json"), "w"))
        cd = os.path.join(ROOT, "runs", "latency", n); port = 8793
        srv = subprocess.Popen([sys.executable, "-m", "agent.server", "--version", "_lat_" + n, "--port", str(port)], cwd=ROOT, env={**os.environ, "CALLS_DIR": cd}, stdout=subprocess.DEVNULL, stderr=subprocess.STDOUT)
        try:
            await asyncio.sleep(3)
            r = await run_scripted_call(f"ws://127.0.0.1:{port}/call", f"lat-{n}", lead, sc, max_s=120)
            await asyncio.sleep(4)
        finally: srv.terminate(); srv.wait(8)
        m = M.compute(os.path.join(cd, f"lat-{n}")); c = json.load(open(os.path.join(cd, f"lat-{n}", "call.json")))
        first = min((t["start_ms"] for t in c["transcript"] if t["role"] == "agent"), default=None)
        out[n] = {"greeting_starts_s": round(first / 1000, 2) if first else None, "response_gap_s": m["response_gap_s"], "prompt_tokens_first_report": c["usage"][0].get("promptTokenCount") if c["usage"] else None,
                  "thoughts_tokens_total": sum(u.get("thoughtsTokenCount", 0) for u in c["usage"]), "reports": len(c["usage"])}
        print(n, json.dumps(out[n]), flush=True)
    json.dump(out, open(os.path.join(ROOT, "experiments", "latency_result.json"), "w"), indent=1)
asyncio.run(main(sys.argv[1:] or list(V)))
