import os, json, glob, hashlib
from .versions import ROOT
SECTIONS = ['identity_style', 'call_flow', 'facts', 'objections', 'safety', 'close']   # editable prompt sections (the raw data block is appended separately and is not editable)

def build_system_prompt(cfg, lead):
    if cfg.get("prompt_dir"):          # sectioned prompt: versions/<v>/<prompt_dir>/<section>.md in SECTIONS order
        d = os.path.join(cfg["_own_dir"], cfg["prompt_dir"]); chunks = []
        for sec in SECTIONS:
            p = os.path.join(d, sec + ".md")
            if os.path.exists(p) and open(p, encoding="utf-8").read().strip():
                t = open(p, encoding="utf-8").read().strip()
                chunks.append(t if sec == "identity_style" else f"## {sec.replace('_', ' ').title()}\n{t}")
        prompt = "\n\n".join(chunks)
    else: prompt = open(os.path.join(cfg["_dir"], cfg["prompt_file"]), encoding="utf-8").read().strip()
    parts = [prompt, "Customer details:\n" + json.dumps(lead, indent=1, ensure_ascii=False)]
    if cfg.get("data_in_prompt") == "raw":
        blocks = []
        for p in sorted(glob.glob(os.path.join(ROOT, "data", "*.md"))):
            blocks.append(f"### {os.path.basename(p)}\n" + open(p, encoding="utf-8").read().strip())
        parts.append("Package information:\n\n" + "\n\n".join(blocks))
    text = "\n\n".join(parts)
    return text, hashlib.sha256(text.encode()).hexdigest()[:16]
