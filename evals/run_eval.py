"""Run a version against simulated customers, judge each call, write runs/<run_id>/.
  python -m evals.run_eval --version baseline --scenarios rohan_honeymoon,skeptical_interrupter [--parallel 2] [--repeat 1]"""
import argparse, asyncio, json, os, subprocess, sys, time, urllib.request
import yaml
from dotenv import load_dotenv
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__))); sys.path.insert(0, ROOT)
from google import genai
from google.genai import types
from evals.sim_caller import run_sim_call
from evals.scripted_caller import run_scripted_call, barge_in_report
from evals import codechecks
from agent import quota
from evals import metrics as M, judge as J
from agent import pricing
from tools.validate_call import validate

def wait_health(port, timeout=40):
    t = time.time()
    while time.time() - t < timeout:
        try:
            if urllib.request.urlopen(f"http://127.0.0.1:{port}/health", timeout=1).status == 200: return True
        except Exception: time.sleep(0.5)
    return False

async def one(i, sc, args, port, run_dir, client, base_lead, rubric, sem):
    async with sem:
        call_id = f"{os.path.basename(run_dir)}-{sc['id']}-{i}"; lead = {**base_lead, **(sc.get("lead_overrides") or {})}
        print(f"[{time.strftime('%H:%M:%S')}] calling {call_id} ...", flush=True)
        if sc.get("steps"): sim = await run_scripted_call(f"ws://127.0.0.1:{port}/call", call_id, lead, sc, max_s=args.max_call_s)
        else:
            sim = await run_sim_call(f"ws://127.0.0.1:{port}/call", call_id, lead, sc, client, args.sim_model, max_s=args.max_call_s)
            quota.log(args.sim_model, "live_session", "sim_customer", not sim["info"]["error"], sim["info"]["error"] or "")
        cdir = os.path.join(run_dir, "calls", call_id)
        for _ in range(60):                                              # the agent writes its log after the hangup
            if os.path.exists(os.path.join(cdir, "call.json")): break
            await asyncio.sleep(0.5)
        await asyncio.sleep(0.5); res = {"call_id": call_id, "scenario": sc["id"], "split": sc["split"], "scripted": bool(sc.get("steps")), "sim_error": sim["info"]["error"]}
        json.dump({"role": "sim_caller", "model": sim["model"], "usage": sim["usage"]}, open(os.path.join(run_dir, f"usage_sim_caller_{call_id}.json"), "w"))
        json.dump({k: v for k, v in sim.items() if k != "usage"}, open(os.path.join(run_dir, f"sim_{call_id}.json"), "w"), indent=1, ensure_ascii=False)
        if not os.path.exists(os.path.join(cdir, "call.json")): res["error"] = "agent wrote no call log"; return res
        res["log_problems"] = validate(cdir); call = json.load(open(os.path.join(cdir, "call.json"))); res["metrics"] = M.compute(cdir)
        res["codechecks"] = codechecks.check_call(call, sc)
        if sim["info"].get("injections"): res["barge_in"] = barge_in_report(sim["info"])
        if args.no_judge: return res
        try:
            j = await asyncio.to_thread(J.judge_call, client, args.judge_model, call, sc, rubric, res["metrics"])
            json.dump({"role": "judge", "model": j["model"], "usage": j["usage"]}, open(os.path.join(run_dir, f"usage_judge_{call_id}.json"), "w"))
            res["judge"] = {k: v for k, v in j.items() if k != "usage"}
            code_fail = [k for k, v in res["codechecks"].items() if not v["passed"]] + (["barge_in"] if any(not b["passed"] for b in res.get("barge_in", [])) else [])
            res["judge"]["gates_failed_judge"] = res["judge"]["gates_failed"]; res["judge"]["gates_failed_code"] = code_fail
            res["judge"]["gates_failed"] = sorted(set(res["judge"]["gates_failed"] + code_fail))
        except Exception as e: res["judge_error"] = f"{type(e).__name__}: {str(e)[:300]}"
        return res

async def amain(args):
    load_dotenv(os.path.join(ROOT, ".env"))
    client = genai.Client(api_key=os.environ["GEMINI_API_KEY"], http_options=types.HttpOptions(api_version="v1beta"))
    args.judge_model = args.judge_model or os.environ.get("JUDGE_MODEL") or "gemini-3.8-flash"; args.sim_model = args.sim_model or os.environ.get("SIM_CALLER_MODEL") or "gemini-3.8-live"
    bank = {p["id"]: p for p in yaml.safe_load(open(os.path.join(ROOT, "evals", "personas.yaml"))) + yaml.safe_load(open(os.path.join(ROOT, "evals", "scripted.yaml")))}
    ids = args.scenarios.split(",") if args.scenarios != "all" else list(bank)
    if args.split: ids = [i for i in bank if bank[i]["split"] == args.split]
    jobs_n = len(ids) * args.repeat
    live = sum(1 for i in ids if not bank[i].get("steps")) * args.repeat
    if args.max_calls and jobs_n > args.max_calls:
        keep = []; 
        for r in range(args.repeat):
            keep += [(i, r) for i in ids]
        keep = keep[:args.max_calls]; ids_r = keep
    else: ids_r = [(i, r) for r in range(args.repeat) for i in ids]
    n_live = sum(1 for i, _ in ids_r if not bank[i].get("steps"))
    print(f"ESTIMATE: {len(ids_r)} calls = {len(ids_r) + n_live} Live sessions ({len(ids_r)} agent on {args.agent_model_note}, {n_live} simulated customers on {args.sim_model}) + {len(ids_r)} judge requests", flush=True)
    if args.estimate_only: return None
    rubric = yaml.safe_load(open(os.path.join(ROOT, "evals", "rubric.yaml"))); base_lead = json.load(open(os.path.join(ROOT, "data", "lead.json")))["lead"]
    run_id = args.run_id or f"{args.version}-{time.strftime('%m%d-%H%M%S')}"; run_dir = os.path.join(ROOT, "runs", run_id); os.makedirs(run_dir, exist_ok=True)
    port = args.port; env = {**os.environ, "CALLS_DIR": os.path.join(run_dir, "calls"), "AGENT_PORT": str(port)}
    srv = subprocess.Popen([sys.executable, "-m", "agent.server", "--version", args.version, "--port", str(port)], cwd=ROOT, env=env, stdout=open(os.path.join(run_dir, "agent_server.log"), "w"), stderr=subprocess.STDOUT)
    try:
        if not wait_health(port): sys.exit("agent server did not start; see " + os.path.join(run_dir, "agent_server.log"))
        sem = asyncio.Semaphore(args.parallel)
        jobs = [one(r, bank[i], args, port, run_dir, client, base_lead, rubric, sem) for i, r in ids_r]
        results = await asyncio.gather(*jobs)
    finally:
        srv.terminate()
        try: srv.wait(8)
        except Exception: srv.kill()
    ok = [r for r in results if r.get("judge")]
    summary = {"run_id": run_id, "version": args.version, "scenarios": ids, "judge_model": args.judge_model, "sim_model": args.sim_model, "n_calls": len(results), "n_judged": len(ok),
               "mean_overall": round(sum(r["judge"]["overall"] for r in ok) / len(ok), 2) if ok else None,
               "gate_failures": sum(len(r["judge"]["gates_failed"]) for r in ok), "calls_with_gate_failure": sum(1 for r in ok if r["judge"]["gates_failed"]),
               "mean_cost_usd": round(sum(r["metrics"]["cost_usd"] or 0 for r in results if r.get("metrics")) / max(1, len([r for r in results if r.get("metrics")])), 4),
               "mean_cost_usd_low": round(sum(r["metrics"]["cost_usd_low"] or 0 for r in results if r.get("metrics")) / max(1, len([r for r in results if r.get("metrics")])), 4),
               "mean_cost_per_min_usd": None, "started": time.strftime("%Y-%m-%d %H:%M:%S")}
    mins = [r["metrics"]["cost_per_min_usd"] for r in results if r.get("metrics") and r["metrics"].get("cost_per_min_usd")]
    summary["mean_cost_per_min_usd"] = round(sum(mins) / len(mins), 4) if mins else None
    json.dump({"summary": summary, "results": results}, open(os.path.join(run_dir, "results.json"), "w"), indent=1, ensure_ascii=False)
    print(json.dumps(summary, indent=1)); return run_dir

if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--version", default="baseline"); ap.add_argument("--scenarios", default="rohan_honeymoon"); ap.add_argument("--split", default=None)
    ap.add_argument("--parallel", type=int, default=1); ap.add_argument("--repeat", type=int, default=1); ap.add_argument("--port", type=int, default=8791)
    ap.add_argument("--run-id", default=None); ap.add_argument("--judge-model", default=None); ap.add_argument("--sim-model", default=None)
    ap.add_argument("--max-calls", type=int, default=0); ap.add_argument("--estimate-only", action="store_true"); ap.add_argument("--agent-model-note", default="the version's first model")
    ap.add_argument("--max-call-s", type=int, default=300); ap.add_argument("--no-judge", action="store_true")
    asyncio.run(amain(ap.parse_args()))
