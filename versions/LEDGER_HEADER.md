## How to read these scores
- The judge is a strict LLM judge (gemini-3.8-flash, temperature 0), one call per scenario. Single-call noise is about +/-0.5 on the 1-5 overall; the same calls judged twice differed by 0.04 (v4: 3.73 vs 3.77).
- "Not applicable" dimensions are scored 1. The scale is not a percentage.
- Code checks (`evals/codechecks.py`) were written after reading v1 transcripts, so part of the gate improvement from v1 to v4 is by construction.
- The v1 baseline mixes old live-bot calls with scripted ones re-run on new wavs.
- **Cost rule:** total dollars / total minutes from raw usageMetadata at paid list prices. Two figures are logged: *conservative* (cached tokens at the text rate; the headline, see `python tools/recompute_cost.py`) and *legacy* (`cost_usd`, cached tokens at the audio rate, overstated). The table below shows the legacy figure (high / low).
- **Cost-cap finding:** early evaluation calls were cut by a $0.50 cost cap. Rows for v4 (7 of 10 calls), v1 (1) and v5 (1) are affected; see each row's note. The cap is off by default now. v4 on the same four scenarios: 3.35 capped, 3.73 uncapped.
- **Final = v4** (+ code-validated payment links and the pronunciation note, see `versions/final/config.json`).

