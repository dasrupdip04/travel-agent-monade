"""Cost from raw usageMetadata reports. Labeled tokens use their per-modality rate; the unlabeled remainder
(prompt/response tokens not covered by the details) is priced pessimistically for cost_usd (audio rate) and
optimistically for cost_usd_low (text rate)."""
import json, os, datetime

_P = json.load(open(os.path.join(os.path.dirname(__file__), "pricing.json")))
MODALITY_IN = {"TEXT": "text_in", "AUDIO": "audio_in", "IMAGE": "video_in", "VIDEO": "video_in", "DOCUMENT": "text_in"}
MODALITY_OUT = {"TEXT": "text_out", "AUDIO": "audio_out", "IMAGE": "text_out", "VIDEO": "text_out"}

def rates(model, on=None):
    m = _P["models"].get(model) or _P["models"].get(model.replace("models/", ""))
    if m is None:
        raise KeyError(f"no price for model {model!r}; add it to agent/pricing.json")
    if "tiers" in m:
        on = on or datetime.date.today().isoformat()
        for t in m["tiers"]:
            if ("until" in t and on <= t["until"]) or ("from" in t and on >= t["from"]):
                return t
        return m["tiers"][-1]
    return m

def _g(d, *names, default=0):
    for n in names:
        if d.get(n) is not None:
            return d[n]
    return default

def _details(d, *names):
    out = {}
    for item in _g(d, *names, default=[]) or []:
        mod = str(_g(item, "modality", default="TEXT")).split(".")[-1].upper()
        out[mod] = out.get(mod, 0) + int(_g(item, "tokenCount", "token_count", default=0))
    return out

def cost_report(entries, on=None):
    """entries: list of {"model": str, "usage": raw usageMetadata dict}. Returns tokens (labeled/unlabeled) and USD."""
    tok = {"prompt_labeled": {}, "prompt_unlabeled": 0, "cached": 0, "response_labeled": {}, "response_unlabeled": 0,
           "thoughts": 0, "tool_use_prompt": 0, "total_reported": 0}
    labeled = unl_hi = unl_lo = 0.0
    for e in entries:
        u, r = e["usage"], rates(e["model"], on)
        P = int(_g(u, "promptTokenCount", "prompt_token_count"))
        D = _details(u, "promptTokensDetails", "prompt_tokens_details")
        C = _details(u, "cacheTokensDetails", "cache_tokens_details")
        c_total = int(_g(u, "cachedContentTokenCount", "cached_content_token_count", default=sum(C.values())))
        unl_p = max(0, P - sum(D.values()))
        for mod, n in D.items():
            tok["prompt_labeled"][mod] = tok["prompt_labeled"].get(mod, 0) + n
            fresh = max(0, n - C.get(mod, 0))
            key = MODALITY_IN.get(mod, "text_in")
            labeled += fresh * r[key] / 1e6
            ck = "cached_" + key.split("_")[0]
            labeled += C.get(mod, 0) * r.get(ck, r[key]) / 1e6
        extra_cached = max(0, c_total - sum(C.values()))
        labeled += extra_cached * r.get("cached_audio", r["audio_in"]) / 1e6
        unl_p = max(0, unl_p - extra_cached)
        tok["cached"] += c_total
        tok["prompt_unlabeled"] += unl_p
        unl_hi += unl_p * r["audio_in"] / 1e6
        unl_lo += unl_p * r["text_in"] / 1e6
        R = int(_g(u, "responseTokenCount", "response_token_count"))
        RD = _details(u, "responseTokensDetails", "response_tokens_details")
        for mod, n in RD.items():
            tok["response_labeled"][mod] = tok["response_labeled"].get(mod, 0) + n
            labeled += n * r[MODALITY_OUT.get(mod, "text_out")] / 1e6
        unl_r = max(0, R - sum(RD.values()))
        tok["response_unlabeled"] += unl_r
        unl_hi += unl_r * r["audio_out"] / 1e6
        unl_lo += unl_r * r["text_out"] / 1e6
        th = int(_g(u, "thoughtsTokenCount", "thoughts_token_count"))
        tu = int(_g(u, "toolUsePromptTokenCount", "tool_use_prompt_token_count"))
        tok["thoughts"] += th; tok["tool_use_prompt"] += tu
        labeled += th * r["text_out"] / 1e6 + tu * r["text_in"] / 1e6
        tok["total_reported"] += int(_g(u, "totalTokenCount", "total_token_count"))
    usd = {"labeled": round(labeled, 6), "unlabeled_high": round(unl_hi, 6), "unlabeled_low": round(unl_lo, 6),
           "high": round(labeled + unl_hi, 6), "low": round(labeled + unl_lo, 6)}
    return {"reports": len(entries), "tokens": tok, "usd": usd, "price_snapshot": _P["snapshot_date"]}


def cost_variants(entries, on=None):
    """Extra figures for call.json (the legacy cost_usd prices cached tokens at the AUDIO-in rate, which overstates a cached text prefix).
    conservative: cached tokens at the text-in rate, no discount.  published_cache: cached tokens at the published cached price for that exact model (gemini-live-1 only)."""
    base = cost_report(entries, on); tot_c = tot_p = 0.0
    for e in entries:
        u, r = e["usage"], rates(e["model"], on); c = int(_g(u, "cachedContentTokenCount", "cached_content_token_count"))
        legacy = c * r.get("cached_audio", r["audio_in"]) / 1e6
        tot_c += c * r["text_in"] / 1e6 - legacy; tot_p += c * r.get("cached_text", r["text_in"]) / 1e6 - legacy
    h = base["usd"]["high"]
    return {"conservative": round(h + tot_c, 6), "published_cache": round(h + tot_p, 6), "legacy_cached_at_audio_rate": h,
            "note": "cached tokens: conservative=text rate; published_cache=cached price only where Google lists one for that model (gemini-live-1); legacy=audio-in rate. Unlabeled non-cached tokens stay at the audio rate in all three."}
