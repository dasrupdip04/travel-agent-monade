# QUOTA ledger (free tier only, no billing)

Updated 2026-12-20 17:13 local. Pacific day today: **2026-12-20** (daily limits reset at midnight Pacific = 13:30 IST).
Cost numbers in results are list-price *equivalents* computed from raw usage; nothing is billed. One key, one project; no limit-dodging.

## Known limits

- `gemini-live-1`: Free: 5 RPM, 20 RPD, 5 concurrent (documented AND confirmed: quota error after ~21 sessions)
- `gemini-4-live`: **Observed on the 2nd key: 1011 quota error after ~25 Live sessions in a day (4-live and 3.8-live both; the daily Live-session cap seems ~20-25)**. Docs: RPM/RPD 'Not set' in docs, TPM 65,000. No cap hit so far (14 sessions + 4 sim sessions on 3.8-live fine)
- `gemini-3.8-live`: Not published on the rate-limit page; no cap hit so far
- `gemini-3.8-flash`: **MEASURED from the 429: 20 generate_content requests/day on Free Tier (GenerateRequestsPerDayPerProjectPerModel-FreeTier). Exhausted on 20 Dec; resets ~13:30 IST 21 Dec**
- `gemini-3.8-flash-tts`: **MEASURED from the 429: 10 requests/day on Free Tier. Exhausted on 20 Dec; resets ~13:30 IST 21 Dec**
- `gemini-3.5-flash-lite`: Not measured; answered a test request after 3.8-flash was exhausted (separate quota)

## Used today (2026-12-20) per model

| Model | Role | Sessions/requests (ok) | Failed | Notes |
|---|---|---|---|---|
| gemini-3.5-flash-lite | judge | 1 | 0 | ledger |
| gemini-3.6-flash | judge | 1 | 1 | ledger |
| gemini-3.8-flash | judge | 10 | 32 | ledger |
| gemini-3.8-flash | optimizer | 2 | 5 | ledger |
| gemini-3.8-flash | (before ledger) | ~14 | | judge calls in smoke runs + calibration (approx.) |
| gemini-3.8-flash-tts | tts | 0 | 1 | ledger |
| gemini-3.8-flash-tts | (before ledger) | ~22 | | caller audio, apology, voice-sample prep (approx.) |
| gemini-3.8-live | agent | 0 | 3 | ledger |
| gemini-3.8-live | sim_customer | 14 | 0 | ledger |
| gemini-3.8-live | (before ledger) | ~6 | | spike probes, smoke 01/02 simulated customers (approx.) |
| gemini-4-live | agent | 38 | 3 | ledger |
| gemini-4-live | (before ledger) | ~28 | | spikes, voice samples, conformance, smoke 01/02 agents (approx.) |
| gemini-live-1 | (before ledger) | ~21 | | probes + limit test: 21 sessions, then the daily quota error (so the cap really is ~20/day) |

## Today's total per model (ledger + pre-ledger estimate)

- `gemini-3.5-flash-lite`: **1**
- `gemini-3.6-flash`: **1**
- `gemini-3.8-flash`: **26**
- `gemini-3.8-flash-tts`: **22**
- `gemini-3.8-live`: **20**
- `gemini-4-live`: **66**
- `gemini-live-1`: **21**

`gemini-live-1`: leave untouched until tomorrow's cost/caching test (needs ~8 sessions).
