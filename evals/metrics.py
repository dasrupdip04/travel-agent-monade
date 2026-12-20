"""Objective call metrics computed from the call log and the stereo recording (no AI involved)."""
import json, os, wave
import numpy as np

def _active(x, thr=350, frame=320, close_gap_ms=300):
    n = len(x) // frame
    rms = np.sqrt(np.mean(x[: n * frame].astype(np.float32).reshape(n, frame) ** 2, axis=1)) if n else np.array([])
    a = rms > thr; g = close_gap_ms // 20; i = 0
    while i < n:                       # fill short gaps so words inside one utterance are one segment
        if not a[i]:
            j = i
            while j < n and not a[j]: j += 1
            if 0 < i and j < n and (j - i) <= g: a[i:j] = True
            i = j
        else: i += 1
    return a

def _segments(a):
    segs, i, n = [], 0, len(a)
    while i < n:
        if a[i]:
            j = i
            while j < n and a[j]: j += 1
            segs.append((i * 0.02, j * 0.02)); i = j
        else: i += 1
    return segs

def compute(call_dir):
    c = json.load(open(os.path.join(call_dir, "call.json"))); m = {}
    ag = [t for t in c["transcript"] if t["role"] == "agent"]; cu = [t for t in c["transcript"] if t["role"] == "caller"]
    words = [len(t["text_raw"].split()) for t in ag]
    m.update(duration_s=c["duration_s"], agent_turns=len(ag), caller_turns=len(cu),
             agent_words_per_turn_mean=round(float(np.mean(words)), 1) if words else 0, agent_words_per_turn_max=max(words) if words else 0,
             agent_longest_turn_s=round(max(((t["end_ms"] - t["start_ms"]) / 1000 for t in ag), default=0), 1),
             first_speaker=(min(c["transcript"], key=lambda t: t["start_ms"])["role"] if c["transcript"] else None),
             caller_interruptions=sum(1 for e in c["events"] if isinstance(e["msg"], dict) and e["msg"].get("type") == "clear"),
             actions=[e["msg"]["name"] for e in c["events"] if isinstance(e["msg"], dict) and e["msg"].get("type") == "action"],
             outcome=c.get("outcome"), models=c.get("models"), usage_reports=len(c["usage"]),
             cost_usd=c.get("cost_usd"), cost_usd_low=c.get("cost_usd_low"),
             cost_per_min_usd=round(c["cost_usd"] / (c["duration_s"] / 60), 4) if c.get("cost_usd") and c["duration_s"] else None,
             cost_per_min_usd_low=round(c["cost_usd_low"] / (c["duration_s"] / 60), 4) if c.get("cost_usd_low") and c["duration_s"] else None)
    wav = os.path.join(call_dir, "audio.wav")
    if os.path.exists(wav):
        w = wave.open(wav); a = np.frombuffer(w.readframes(w.getnframes()), dtype="<i2").reshape(-1, 2)
        L, R = _active(a[:, 0]), _active(a[:, 1]); n = min(len(L), len(R)); L, R = L[:n], R[:n]
        m["talk_over_s"] = round(float(np.sum(L & R)) * 0.02, 1)
        m["agent_speech_s"] = round(float(np.sum(R)) * 0.02, 1); m["caller_speech_s"] = round(float(np.sum(L)) * 0.02, 1)
        gaps = []
        rsegs = _segments(R)
        for s, e in _segments(L):                              # caller stops -> how long until Ria starts
            nxt = [rs for rs, _ in rsegs if rs >= e - 0.02]
            if nxt and (nxt[0] - e) < 15: gaps.append(round(nxt[0] - e, 2))
        m["response_gap_s"] = {"n": len(gaps), "median": round(float(np.median(gaps)), 2) if gaps else None,
                               "p90": round(float(np.percentile(gaps, 90)), 2) if gaps else None, "max": max(gaps) if gaps else None}
    return m
