"""Rebuild SPEND.md from raw usage: agent calls (calls/*/call.json), simulated callers / judge / optimizer (runs/**/usage_*.json),
and Stage-0 spikes (spikes/out/*.json). Prices: agent/pricing.json. Run after every batch of calls."""
import glob, json, os, sys, time
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from agent import pricing
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
BILLING = os.environ.get("BILLING_STATUS", "unknown (free tier behaviour observed; dashboard check pending)")
CAP, STOP = 50.0, 35.0

def add(rows, cat, entries, n=1):
    if not entries: return
    r = pricing.cost_report(entries); row = rows.setdefault(cat, {"items": 0, "reports": 0, "lab": 0, "unl": 0, "low": 0.0, "high": 0.0})
    t = r["tokens"]; row["items"] += n; row["reports"] += r["reports"]
    row["lab"] += sum(t["prompt_labeled"].values()) + sum(t["response_labeled"].values()) + t["thoughts"]
    row["unl"] += t["prompt_unlabeled"] + t["response_unlabeled"]; row["low"] += r["usd"]["low"]; row["high"] += r["usd"]["high"]

rows = {}
for f in sorted(glob.glob(os.path.join(ROOT, "calls", "*", "call.json"))):
    c = json.load(open(f)); add(rows, "agent calls (calls/)", [{"model": x["model"], "usage": u} for u, x in zip(c["usage"], c.get("usage_index", []))])
for f in sorted(glob.glob(os.path.join(ROOT, "runs", "**", "usage_*.json"), recursive=True)):
    c = json.load(open(f)); add(rows, c.get("role", "other") , [{"model": c["model"], "usage": u} for u in c["usage"]])
sp = []
for f in glob.glob(os.path.join(ROOT, "spikes", "out", "call_*.json")):
    d = json.load(open(f)); sp += [{"model": d["model"], "usage": x["usage"]} for x in d["usage"]]
for f in glob.glob(os.path.join(ROOT, "spikes", "out", "bargein_*.json")):
    d = json.load(open(f)); m = os.path.basename(f)[len("bargein_"):-5]; sp += [{"model": m, "usage": x["u"]} for x in d["usage"]]
add(rows, "stage-0 spikes (partial: probes/TTS not logged)", sp)
tot_low = sum(r["low"] for r in rows.values()); tot_high = sum(r["high"] for r in rows.values())
L = [f"# SPEND (list-price equivalent, computed from raw usage)", "",
     f"Updated: {time.strftime('%Y-%m-%d %H:%M %Z')}  |  Billing: {BILLING}", f"Project cap ${CAP:.0f}; stop and ask above ${STOP:.0f}. Price snapshot: agent/pricing.json.",
     "Unlabeled tokens = prompt/response tokens not covered by per-modality details. `low` prices them at the text rate, `high` at the audio rate (headline).", "",
     "| Category | Items | Usage reports | Labeled tokens | Unlabeled tokens | USD low | USD high |", "|---|---|---|---|---|---|---|"]
for k, r in rows.items(): L.append(f"| {k} | {r['items']} | {r['reports']} | {r['lab']:,} | {r['unl']:,} | {r['low']:.3f} | {r['high']:.3f} |")
L += [f"| **Total** | | | | | **{tot_low:.2f}** | **{tot_high:.2f}** |", "",
      f"Remaining vs cap (high estimate): ${CAP - tot_high:.2f}. " + ("**OVER the $35 stop line: ask the owner before spending more.**" if tot_high > STOP else "Under the $35 stop line."),
      "", "Not captured: Gemini TTS calls (caller audio, voice samples, apology audio) and a few untracked spike probes; each is a fraction of a cent to a few cents."]
open(os.path.join(ROOT, "SPEND.md"), "w").write("\n".join(L) + "\n"); print("\n".join(L[-8:]))
