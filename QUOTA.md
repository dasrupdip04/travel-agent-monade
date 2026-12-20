# QUOTA ledger (free tier only, no billing)

Updated 2026-12-20 15:29 local. Pacific day today: **2026-12-20** (daily limits reset at midnight Pacific = 13:30 IST).
Cost numbers in results are list-price *equivalents* computed from raw usage; nothing is billed. One key, one project; no limit-dodging.

## Known limits

- `gemini-live-1`: Free: 5 RPM, 20 RPD, 5 concurrent (documented AND confirmed: quota error after ~21 sessions)
- `gemini-4-live`: Free: RPM/RPD 'Not set' in docs, TPM 65,000. No cap hit so far
- `gemini-3.8-live`: Not published on the rate-limit page; no cap hit so far
- `gemini-3.8-flash`: Not published on the rate-limit page; no cap hit so far (503 'high demand' seen)
- `gemini-3.8-flash-tts`: Not published on the rate-limit page; no cap hit so far (503 'high demand' seen)

## Used today (2026-12-20) per model

| Model | Role | Sessions/requests (ok) | Failed | Notes |
|---|---|---|---|---|
| gemini-3.8-flash | (before ledger) | ~14 | | judge calls in smoke runs + calibration (approx.) |
| gemini-3.8-flash-tts | tts | 0 | 1 | ledger |
| gemini-3.8-flash-tts | (before ledger) | ~22 | | caller audio, apology, voice-sample prep (approx.) |
| gemini-3.8-live | (before ledger) | ~6 | | spike probes, smoke 01/02 simulated customers (approx.) |
| gemini-4-live | agent | 5 | 0 | ledger |
| gemini-4-live | (before ledger) | ~28 | | spikes, voice samples, conformance, smoke 01/02 agents (approx.) |
| gemini-live-1 | (before ledger) | ~21 | | probes + limit test: 21 sessions, then the daily quota error (so the cap really is ~20/day) |
| m-a | agent | 12 | 2 | ledger |
| m-b | agent | 2 | 0 | ledger |

## Today's total per model (ledger + pre-ledger estimate)

- `gemini-3.8-flash`: **14**
- `gemini-3.8-flash-tts`: **22**
- `gemini-3.8-live`: **6**
- `gemini-4-live`: **33**
- `gemini-live-1`: **21**
- `m-a`: **12**
- `m-b`: **2**

`gemini-live-1`: leave untouched until tomorrow's cost/caching test (needs ~8 sessions).
