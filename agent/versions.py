import json, os, hashlib
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))

def load_version(name):
    d = os.path.join(ROOT, "versions", name)
    cfg = json.load(open(os.path.join(d, "config.json")))
    if "extends" in cfg:
        base = load_version(cfg["extends"]); base.update({k: v for k, v in cfg.items() if k != "extends"})
        base["extends"] = cfg["extends"]; cfg = base
        if "prompt_dir" in json.load(open(os.path.join(d, "config.json"))): cfg["_own_dir"] = d
    else:
        cfg["_dir"] = d
    cfg.setdefault("_dir", d); cfg.setdefault("_own_dir", d)
    env = os.environ.get("LIVE_MODEL_CHAIN")          # e.g. "gemini-4-live,gemini-3.8-live" while live-1 is quota-locked
    if env: cfg["model_chain"] = [m.strip() for m in env.split(",") if m.strip()]
    if os.environ.get("MAX_CALL_SECONDS"): cfg["max_call_seconds"] = int(os.environ["MAX_CALL_SECONDS"])
    return cfg
