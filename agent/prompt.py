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
    lead_block = "Customer details:\n" + json.dumps(lead, indent=1, ensure_ascii=False)
    data_block = None
    if cfg.get("data_in_prompt") == "raw":
        ddir = os.path.join(ROOT, cfg.get("data_dir", "data")); blocks, lead_trip = [], None
        for p in sorted(glob.glob(os.path.join(ddir, "*.md"))):
            body = open(p, encoding="utf-8").read().strip()
            if cfg.get("prompt_order") == "data_first" and os.path.basename(p) == "custom_trip_builder_flow.md" and "## The lead's trip" in body:
                a, rest = body.split("## The lead's trip", 1)
                trip, _, tail = rest.partition("\n## ")
                body = a.rstrip() + ("\n\n## " + tail if tail else ""); lead_trip = "## The lead's trip" + trip
            blocks.append(f"### {os.path.basename(p)}\n" + body)
        if lead_trip: blocks.append("### lead_trip_example (only use this if it matches the customer details below; it is one example lead's builder trip)\n" + lead_trip.strip())
        data_block = "Package information:\n\n" + "\n\n".join(blocks)
    if cfg.get("prompt_order") == "data_first":     # stable prefix first (sections, data), the per-call lead last: friendlier to implicit prefix caching
        parts = [prompt] + ([data_block] if data_block else []) + [lead_block]
    else: parts = [prompt, lead_block] + ([data_block] if data_block else [])
    if cfg.get("voice_note"): parts.insert(0, cfg["voice_note"])      # delivery-only note (pronunciation); no change to what Ria says
    text = "\n\n".join(parts)
    return text, hashlib.sha256(text.encode()).hexdigest()[:16]
