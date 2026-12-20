# SPEND (list-price equivalent, computed from raw usage)

Updated: 2026-12-20 15:00 IST  |  Billing: unknown (free tier behaviour observed; dashboard check pending)
Project cap $50; stop and ask above $35. Price snapshot: agent/pricing.json.
Unlabeled tokens = prompt/response tokens not covered by per-modality details. `low` prices them at the text rate, `high` at the audio rate (headline).

| Category | Items | Usage reports | Labeled tokens | Unlabeled tokens | USD low | USD high |
|---|---|---|---|---|---|---|
| agent calls (calls/) | 1 | 1 | 23,094 | 24,490 | 0.041 | 0.099 |
| sim_caller | 4 | 24 | 56,627 | 139,122 | 0.494 | 0.867 |
| judge | 8 | 8 | 212,558 | 0 | 0.214 | 0.214 |
| stage-0 spikes (partial: probes/TTS not logged) | 1 | 7 | 11,805 | 25,127 | 0.070 | 0.144 |
| **Total** | | | | | **0.82** | **1.32** |

Remaining vs cap (high estimate): $48.68. Under the $35 stop line.

Not captured: Gemini TTS calls (caller audio, voice samples, apology audio) and a few untracked spike probes; each is a fraction of a cent to a few cents.
