"""Check a calls/<id>/ folder against INTERFACE.md's call-log requirements. Exit code 1 on any problem."""
import json, os, sys, wave

def validate(d):
    errs = []
    p = lambda n: os.path.join(d, n)
    if not os.path.exists(p("audio.wav")): errs.append("missing audio.wav")
    else:
        w = wave.open(p("audio.wav"))
        if (w.getnchannels(), w.getframerate(), w.getsampwidth()) != (2, 16000, 2): errs.append(f"audio.wav must be stereo 16 kHz 16-bit, got {w.getnchannels()}ch {w.getframerate()}Hz")
    if not os.path.exists(p("call.json")): return errs + ["missing call.json"]
    c = json.load(open(p("call.json")))
    for k in ("call_id", "version", "duration_s", "models", "transcript", "events", "usage", "cost_usd"):
        if k not in c: errs.append(f"call.json missing '{k}'")
    if errs: return errs
    if os.path.basename(d.rstrip("/")) != c["call_id"]: errs.append("folder name != call_id")
    for i, t in enumerate(c["transcript"]):
        if t.get("role") not in ("agent", "caller"): errs.append(f"turn {i}: bad role")
        for k in ("text", "start_ms", "end_ms"):
            if k not in t: errs.append(f"turn {i}: missing {k}")
        if t.get("end_ms", 0) < t.get("start_ms", 0): errs.append(f"turn {i}: end before start")
    if os.path.exists(p("audio.wav")):
        dur = wave.open(p("audio.wav")).getnframes() / 16000
        if abs(dur - c["duration_s"]) > 1.0: errs.append(f"audio length {dur:.1f}s vs duration_s {c['duration_s']}")
    names = {"send_payment_link": {"package_name", "departure_date", "travellers", "amount_now_inr", "total_trip_inr"}, "send_whatsapp_details": {"package_name"},
             "request_callback": {"when", "with_human_expert"}, "mark_do_not_call": {"reason"}}
    for e in c["events"]:
        m = e["msg"]
        if isinstance(m, dict) and m.get("type") == "action":
            if m.get("name") in names and set(m.get("args", {})) != names[m["name"]]: errs.append(f"action {m['name']} args {sorted(m.get('args', {}))} != {sorted(names[m['name']])}")
    if c["usage"] and not isinstance(c["usage"][0], dict): errs.append("usage must be a list of raw usageMetadata dicts")
    if len(c["usage"]) != len(c.get("usage_index", c["usage"])): errs.append("usage / usage_index length mismatch")
    return errs

if __name__ == "__main__":
    bad = 0
    for d in sys.argv[1:]:
        e = validate(d); print(("OK   " if not e else "FAIL ") + d, *e, sep="\n     " if e else "") if e else print("OK   " + d); bad += bool(e)
    sys.exit(1 if bad else 0)
