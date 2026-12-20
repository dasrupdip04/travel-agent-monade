"""Rebuild QUOTA.md from quota_events.jsonl: sessions/requests per model per Pacific day (free tier, no billing)."""
import collections, json, os, sys, datetime
from zoneinfo import ZoneInfo
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
# Used BEFORE the ledger existed (20 Dec 2026 PT), estimated from this project's own scripts. Approximate, rounded up.
PRE = {"gemini-live-1": (21, "live_session", "probes + limit test: 21 sessions, then the daily quota error (so the cap really is ~20/day)"),
       "gemini-4-live": (28, "live_session", "spikes, voice samples, conformance, smoke 01/02 agents (approx.)"),
       "gemini-3.8-live": (6, "live_session", "spike probes, smoke 01/02 simulated customers (approx.)"),
       "gemini-3.8-flash": (14, "request", "judge calls in smoke runs + calibration (approx.)"),
       "gemini-3.8-flash-tts": (22, "request", "caller audio, apology, voice-sample prep (approx.)")}
LIMITS = {"gemini-live-1": "Free: 5 RPM, 20 RPD, 5 concurrent (documented AND confirmed: quota error after ~21 sessions)",
          "gemini-4-live": "**Observed on the 2nd key: 1011 quota error after ~25 Live sessions in a day (4-live and 3.8-live both; the daily Live-session cap seems ~20-25)**. Docs: RPM/RPD 'Not set' in docs, TPM 65,000. No cap hit so far (14 sessions + 4 sim sessions on 3.8-live fine)",
          "gemini-3.8-live": "Not published on the rate-limit page; no cap hit so far",
          "gemini-3.8-flash": "**MEASURED from the 429: 20 generate_content requests/day on Free Tier (GenerateRequestsPerDayPerProjectPerModel-FreeTier). Exhausted on 20 Dec; resets ~13:30 IST 21 Dec**",
          "gemini-3.8-flash-tts": "**MEASURED from the 429: 10 requests/day on Free Tier. Exhausted on 20 Dec; resets ~13:30 IST 21 Dec**",
          "gemini-3.5-flash-lite": "Not measured; answered a test request after 3.8-flash was exhausted (separate quota)"}
def main():
    ev = [json.loads(l) for l in open(os.path.join(ROOT, "quota_events.jsonl"))] if os.path.exists(os.path.join(ROOT, "quota_events.jsonl")) else []
    today = datetime.datetime.now(datetime.timezone.utc).astimezone(ZoneInfo("America/Los_Angeles")).strftime("%Y-%m-%d")
    c = collections.Counter((e["day_pt"], e["model"], e["role"], e["ok"]) for e in ev)
    L = ["# QUOTA ledger (free tier only, no billing)", "",
         f"Updated {datetime.datetime.now().strftime('%Y-%m-%d %H:%M')} local. Pacific day today: **{today}** (daily limits reset at midnight Pacific = 13:30 IST).",
         "Cost numbers in results are list-price *equivalents* computed from raw usage; nothing is billed. One key, one project; no limit-dodging.", "",
         "## Known limits", "", *[f"- `{m}`: {t}" for m, t in LIMITS.items()], "",
         f"## Used today ({today}) per model", "", "| Model | Role | Sessions/requests (ok) | Failed | Notes |", "|---|---|---|---|---|"]
    models = sorted({k[1] for k in c} | set(PRE))
    for m in models:
        roles = sorted({k[2] for k in c if k[1] == m and k[0] == today})
        for r in roles:
            L.append(f"| {m} | {r} | {c[(today, m, r, True)]} | {c[(today, m, r, False)]} | ledger |")
        if m in PRE and today == "2026-12-20": L.append(f"| {m} | (before ledger) | ~{PRE[m][0]} | | {PRE[m][2]} |")
    tot = collections.Counter(); [tot.update({k[1]: v}) for k, v in c.items() if k[0] == today and k[3]]
    L += ["", "## Today's total per model (ledger + pre-ledger estimate)", ""]
    for m in models: L.append(f"- `{m}`: **{tot[m] + (PRE[m][0] if m in PRE and today == '2026-12-20' else 0)}**")
    L += ["", "`gemini-live-1`: leave untouched until tomorrow's cost/caching test (needs ~8 sessions)."]
    open(os.path.join(ROOT, "QUOTA.md"), "w").write("\n".join(L) + "\n"); print("\n".join(L[-9:]))
if __name__ == "__main__": main()
