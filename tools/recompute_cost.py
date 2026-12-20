"""Recompute cost from the raw usageMetadata stored in call.json, with no API calls and without trusting any stored dollar field.
THE RULE (one rule for every version): cost per minute = total dollars / total call minutes, over all calls of that version in the given files.
  conservative (headline): labeled tokens at their modality's published list price; cached tokens at the TEXT rate (no cache discount);
                           unlabeled prompt tokens at audio-in; unlabeled response tokens at audio-out.
  legacy (logged as cost_usd): same, but cached tokens at the audio-in rate. Overstates a cached text prefix. Shown for transparency only.
Also checks each call's recomputed conservative number against the `cost_variants.conservative` stored in call.json.
  python tools/recompute_cost.py [glob ...]   (default: the archived dev+held-out calls in versions/*/recordings, the same set the ledger scores; pass runs/*/calls/*/call.json for scratch runs)"""
import glob, json, os, sys, collections
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__))); sys.path.insert(0, ROOT)
from tools.cost_table import buckets

def main(pats):
    files = sorted({f for p in pats for f in glob.glob(p)}); rows = collections.OrderedDict(); bad = 0; seen = set()
    for f in files:
        c = json.load(open(f))
        if not c.get("usage") or not c.get("usage_index") or c.get("call_id") in seen: continue      # a call archived in two splits (re-scored) counts once
        seen.add(c.get("call_id"))
        ver = c.get("version") or "?"; _, _, tot = buckets(c); r = rows.setdefault(ver, {"calls": 0, "min": 0.0, "cons": 0.0, "legacy": 0.0})
        r["calls"] += 1; r["min"] += c["duration_s"] / 60; r["cons"] += tot["conservative"]; r["legacy"] += tot["legacy"]
        st = (c.get("cost_variants") or {}).get("conservative")
        if st is not None and abs(st - tot["conservative"]) > 0.01 * max(1, tot["conservative"]): bad += 1; print(f"  MISMATCH {f}: stored {st} vs recomputed {tot['conservative']:.4f}")
    print(f"{'version':9}{'calls':>6}{'minutes':>9}{'total $ (cons.)':>17}{'$/min conservative':>20}{'$/min legacy':>14}")
    for v, r in rows.items(): print(f"{v:9}{r['calls']:>6}{r['min']:>9.1f}{r['cons']:>17.3f}{r['cons']/r['min']:>20.3f}{r['legacy']/r['min']:>14.3f}")
    print(f"\n{len(files)} files; {bad} per-call mismatches vs stored cost_variants.conservative (calls recorded before that field existed are skipped in the check)")
if __name__ == "__main__": main(sys.argv[1:] or ["versions/*/recordings/*/*.call.json"])
