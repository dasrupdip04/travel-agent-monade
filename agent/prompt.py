import os, json, glob, hashlib
from .versions import ROOT

def build_system_prompt(cfg, lead):
    prompt = open(os.path.join(cfg["_dir"], cfg["prompt_file"]), encoding="utf-8").read().strip()
    parts = [prompt, "Customer details:\n" + json.dumps(lead, indent=1, ensure_ascii=False)]
    if cfg.get("data_in_prompt") == "raw":
        blocks = []
        for p in sorted(glob.glob(os.path.join(ROOT, "data", "*.md"))):
            blocks.append(f"### {os.path.basename(p)}\n" + open(p, encoding="utf-8").read().strip())
        parts.append("Package information:\n\n" + "\n\n".join(blocks))
    text = "\n\n".join(parts)
    return text, hashlib.sha256(text.encode()).hexdigest()[:16]
