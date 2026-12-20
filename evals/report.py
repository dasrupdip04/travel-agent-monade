"""Static HTML report: runs/*/results.json -> report/index.html (audio players, transcripts, scores, gates, cost)."""
import glob, html, json, os, sys
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
esc = lambda s: html.escape(str(s))

def call_block(run, r):
    cid = r["call_id"]; base = f"../runs/{run}/calls/{cid}"; cj = os.path.join(ROOT, "runs", run, "calls", cid, "call.json")
    out = [f"<details><summary><b>{esc(r['scenario'])}</b> ({esc(r.get('split',''))}) &nbsp; "]
    j = r.get("judge"); m = r.get("metrics") or {}
    if j: out.append(f"overall <b>{j['overall']}</b> &nbsp; gates failed: <b style='color:{'#b3261e' if j['gates_failed'] else '#1a7f4b'}'>{esc(', '.join(j['gates_failed']) or 'none')}</b> &nbsp; ")
    if m: out.append(f"{m.get('duration_s')}s &nbsp; ${m.get('cost_usd')} (low ${m.get('cost_usd_low')}) &nbsp; ${m.get('cost_per_min_usd')}/min")
    out.append("</summary><div class='b'>")
    if os.path.exists(cj):
        out.append(f"<audio controls preload='none' src='{base}/audio.wav'></audio> <small>left = customer, right = Ria as heard</small>")
        c = json.load(open(cj)); d = c.get("cost_detail", {}); t = d.get("tokens", {})
        out.append(f"<p><small>models {esc(c.get('models'))} &middot; outcome <b>{esc(c.get('outcome'))}</b> &middot; usage reports {len(c['usage'])} &middot; labeled tokens: prompt {esc(t.get('prompt_labeled'))} response {esc(t.get('response_labeled'))} thoughts {t.get('thoughts')} &middot; <b>unlabeled</b> prompt {t.get('prompt_unlabeled'):,} response {t.get('response_unlabeled'):,}</small></p>")
        out.append("<table class='t'>")
        for i, x in enumerate(c["transcript"]):
            cut = " <i>(cut by interruption)</i>" if x.get("cut_by_interruption") else ""
            out.append(f"<tr class='{x['role']}'><td>{i}</td><td>{x['start_ms']/1000:.1f}s</td><td>{x['role']}</td><td>{esc(x['text'])}{cut}<br><small class='raw'>{esc(x['text_raw'])}</small></td></tr>")
        out.append("</table>")
        acts = [e["msg"] for e in c["events"] if isinstance(e["msg"], dict) and e["msg"].get("type") in ("action", "end")]
        if acts: out.append(f"<p><b>Actions:</b> <code>{esc(json.dumps(acts, ensure_ascii=False))}</code></p>")
    if j:
        v = j["verdict"]; out.append("<p><b>Scores:</b> " + ", ".join(f"{esc(k)} {s}" for k, s in j["dimension_scores"].items()) + "</p>")
        out.append("<p><b>Gates:</b> " + "; ".join(f"{'FAIL' if g['applicable'] and not g['passed'] else ('n/a' if not g['applicable'] else 'ok')} {esc(g['id'])}" for g in v["gates"]) + "</p>")
        out.append(f"<p><b>Summary:</b> {esc(v['summary'])}</p><p><b>Problems:</b> {esc(' | '.join(v['top_problems']))}<br><b>Strengths:</b> {esc(' | '.join(v['top_strengths']))}</p>")
        if v["factual_errors"]: out.append("<p><b>Factual errors:</b><br>" + "<br>".join(f"turn {e['turn']}: {esc(e['claim'])} &rarr; <i>{esc(e['truth'])}</i>" for e in v["factual_errors"]) + "</p>")
    if m: out.append(f"<p><small>metrics: {esc(json.dumps({k: v for k, v in m.items() if k not in ('cost_usd','cost_usd_low','models')}, ensure_ascii=False))}</small></p>")
    for k in ("sim_error", "judge_error", "error"):
        if r.get(k): out.append(f"<p style='color:#b3261e'>{k}: {esc(r[k])}</p>")
    out.append("</div></details>"); return "".join(out)

def main():
    runs = sorted(glob.glob(os.path.join(ROOT, "runs", "*", "results.json")), key=os.path.getmtime, reverse=True)
    page = ["<!doctype html><meta charset='utf-8'><title>Ria eval report</title><style>body{font:14px/1.45 system-ui;max-width:1000px;margin:20px auto;padding:0 14px;color:#1d2433}"
            "details{border:1px solid #d8dce6;border-radius:8px;margin:8px 0;padding:6px 10px}summary{cursor:pointer}.b{padding:8px 4px}.t{border-collapse:collapse;width:100%}"
            ".t td{border-top:1px solid #eef0f5;padding:4px 6px;vertical-align:top}.t tr.agent td:nth-child(3){color:#0b57d0}.t tr.caller td:nth-child(3){color:#7a4a00}.raw{color:#7b8294}"
            "h2{margin-top:28px}code{font-size:12px;word-break:break-all}</style><h1>Ria evaluation report</h1><p>Generated from <code>runs/*/results.json</code>. Audio: left channel = customer, right = Ria as heard.</p>"]
    for f in runs:
        d = json.load(open(f)); s = d["summary"]
        page.append(f"<h2>{esc(s['run_id'])}</h2><p>version <b>{esc(s['version'])}</b> &middot; {s['n_judged']}/{s['n_calls']} judged &middot; mean overall <b>{s['mean_overall']}</b> &middot; calls with a failed gate <b>{s['calls_with_gate_failure']}</b> &middot; mean cost/call ${s['mean_cost_usd']} (low ${s['mean_cost_usd_low']}) &middot; ${s['mean_cost_per_min_usd']}/min &middot; judge {esc(s['judge_model'])} &middot; sim {esc(s['sim_model'])}</p>")
        page += [call_block(s["run_id"], r) for r in d["results"]]
    os.makedirs(os.path.join(ROOT, "report"), exist_ok=True)
    open(os.path.join(ROOT, "report", "index.html"), "w").write("".join(page) if runs else "".join(page) + "<p>No runs yet.</p>"); print("wrote report/index.html for", len(runs), "runs")
if __name__ == "__main__": main()
