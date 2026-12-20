"""Quota ledger: one JSON line per Live session / API request, so QUOTA.md can show usage per model per day (free tier, no billing).
Pacific date is used because Google resets daily limits at midnight Pacific."""
import json, os, time, datetime
from zoneinfo import ZoneInfo
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
PATH = os.environ.get("QUOTA_LEDGER", os.path.join(ROOT, "quota_events.jsonl"))

def log(model, kind, role, ok=True, note=""):
    """kind: live_session | request.   role: agent | sim_customer | judge | optimizer | tts | probe."""
    now = datetime.datetime.now(datetime.timezone.utc)
    ev = {"ts": now.strftime("%Y-%m-%dT%H:%M:%SZ"), "day_pt": now.astimezone(ZoneInfo("America/Los_Angeles")).strftime("%Y-%m-%d"),
          "model": model, "kind": kind, "role": role, "ok": ok}
    if note: ev["note"] = note[:160]
    try:
        with open(PATH, "a") as f: f.write(json.dumps(ev) + "\n")
    except Exception: pass
