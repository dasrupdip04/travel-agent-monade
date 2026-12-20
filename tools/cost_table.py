"""Per-bucket cost table from raw usage reports (no API calls). Two pricing rules per call:
  conservative      : labeled tokens at their modality rate; cached tokens at the TEXT rate (no cache discount, because the cached prefix is the text prompt);
                      other unlabeled prompt tokens at the audio-in rate; unlabeled response tokens at the audio-out rate.
  published_cache   : same, but cached tokens at Google's published cached price for that exact model, only where one exists (gemini-live-1 only; none for gemini-4-live).
  legacy (cost_usd) : what call.json already stores: cached tokens at the AUDIO-in rate (3.00/M) -> overstated for a text prefix.
Cost is reported as total dollars / total minutes.   python tools/cost_table.py [glob ...]"""
import glob, json, os, sys, collections
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__))); sys.path.insert(0, ROOT)
from agent import pricing

def g(d, *n, default=0):
    for k in n:
        if d.get(k) is not None: return d[k]
    return default
def det(d, *n):
    o = {}
    for it in g(d, *n, default=[]) or []:
        m = str(g(it, "modality", default="TEXT")).split(".")[-1].upper(); o[m] = o.get(m, 0) + int(g(it, "tokenCount", "token_count"))
    return o

def buckets(call):
    B = collections.Counter(); usd = collections.Counter()
    for u, ix in zip(call["usage"], call["usage_index"]):
        r = pricing.rates(ix["model"]); cp = r.get("cached_text")
        P = int(g(u, "promptTokenCount")); D = det(u, "promptTokensDetails"); c = int(g(u, "cachedContentTokenCount"))
        text, audio = D.get("TEXT", 0), D.get("AUDIO", 0); unl = max(0, P - sum(D.values()))
        B["text_prompt_labeled"] += text; B["audio_prompt_labeled"] += audio; B["unlabeled_prompt_incl_cached"] += unl; B["cached"] += c
        unl_fresh = max(0, unl - c)                       # cached tokens were counted by our old calculator inside the unlabeled remainder
        usd["text_prompt"] += text * r["text_in"] / 1e6; usd["audio_prompt"] += audio * r["audio_in"] / 1e6
        usd["unlabeled_fresh"] += unl_fresh * r["audio_in"] / 1e6
        usd["cached_conservative"] += c * r["text_in"] / 1e6; usd["cached_published"] += c * (cp if cp is not None else r["text_in"]) / 1e6
        usd["cached_legacy"] += c * r["audio_in"] / 1e6
        R = int(g(u, "responseTokenCount")); RD = det(u, "responseTokensDetails"); ra = RD.get("AUDIO", 0); rt = RD.get("TEXT", 0); ru = max(0, R - ra - rt)
        B["response_audio"] += ra; B["response_unlabeled"] += ru; B["thoughts"] += int(g(u, "thoughtsTokenCount"))
        usd["response"] += (ra + ru) * r["audio_out"] / 1e6 + rt * r["text_out"] / 1e6 + int(g(u, "thoughtsTokenCount")) * r["text_out"] / 1e6
    base = usd["text_prompt"] + usd["audio_prompt"] + usd["unlabeled_fresh"] + usd["response"]
    return B, usd, {"conservative": base + usd["cached_conservative"], "published_cache": base + usd["cached_published"], "legacy": base + usd["cached_legacy"]}

def main(patterns):
    rows = collections.defaultdict(lambda: {"calls": 0, "min": 0.0, "cons": 0.0, "pub": 0.0, "legacy": 0.0, "stored": 0.0, "B": collections.Counter(), "U": collections.Counter()})
    for pat in patterns:
        for f in sorted(glob.glob(pat)):
            c = json.load(open(f)); v = f.split("versions/")[1].split("/")[0] if "versions/" in f else "?"
            if not c.get("usage"): continue
            B, U, tot = buckets(c); r = rows[v]; r["calls"] += 1; r["min"] += c["duration_s"] / 60; r["cons"] += tot["conservative"]; r["pub"] += tot["published_cache"]; r["legacy"] += tot["legacy"]; r["stored"] += c.get("cost_usd") or 0
            r["B"].update(B); r["U"].update(U)
    print(f"{'ver':5}{'calls':>6}{'min':>7} | {'$/min conservative':>19}{'published-cache':>17}{'legacy(stored)':>16} | tokens: text-prompt  audio-prompt  unlabeled(+cached)  cached  response")
    for v, r in sorted(rows.items()):
        m = r["min"]; B = r["B"]
        print(f"{v:5}{r['calls']:>6}{m:>7.1f} | {r['cons']/m:>19.3f}{r['pub']/m:>17.3f}{r['legacy']/m:>16.3f} | {B['text_prompt_labeled']:>11}{B['audio_prompt_labeled']:>14}{B['unlabeled_prompt_incl_cached']:>20}{B['cached']:>8}{B['response_audio']+B['response_unlabeled']:>10}")
        U = r["U"]; print(f"      $ buckets: text_prompt {U['text_prompt']:.3f}  audio_prompt {U['audio_prompt']:.3f}  unlabeled_fresh {U['unlabeled_fresh']:.3f}  cached(cons) {U['cached_conservative']:.3f}  cached(legacy@audio) {U['cached_legacy']:.3f}  response {U['response']:.3f}")
    json.dump({v: {"calls": r["calls"], "minutes": round(r["min"], 2), "usd_per_min_conservative": round(r["cons"] / r["min"], 4), "usd_per_min_published_cache": round(r["pub"] / r["min"], 4), "usd_per_min_legacy": round(r["legacy"] / r["min"], 4)} for v, r in rows.items()}, open(os.path.join(ROOT, "experiments", "cost_table.json"), "w"), indent=1)
if __name__ == "__main__": main(sys.argv[1:] or ["versions/*/recordings/*/*.call.json"])
