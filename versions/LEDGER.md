# Version ledger (every candidate, accepted or not)

## How to read these scores
- The judge is a strict LLM judge (gemini-3.8-flash, temperature 0), one call per scenario. Single-call noise is about +/-0.5 on the 1-5 overall; the same calls judged twice differed by 0.04 (v4: 3.73 vs 3.77).
- "Not applicable" dimensions are scored 1. The scale is not a percentage.
- Code checks (`evals/codechecks.py`) were written after reading v1 transcripts, so part of the gate improvement from v1 to v4 is by construction.
- The v1 baseline mixes old live-bot calls with scripted ones re-run on new wavs.
- **Cost rule:** total dollars / total minutes from raw usageMetadata at paid list prices. Two figures are logged: *conservative* (cached tokens at the text rate; the headline, see `python tools/recompute_cost.py`) and *legacy* (`cost_usd`, cached tokens at the audio rate, overstated). The table below shows the legacy figure (high / low).
- **Cost-cap finding:** early evaluation calls were cut by a $0.50 cost cap. Rows for v4 (7 of 10 calls), v1 (1) and v5 (1) are affected; see each row's note. The cap is off by default now. v4 on the same four scenarios: 3.35 capped, 3.73 uncapped.
- **Final = v4** (+ code-validated payment links and the pronunciation note, see `versions/final/config.json`).

| Version | Parent | Author | Status | Dev score | Held-out | Dev gate failures | Cost/min (high / low) | Changed | Why |
|---|---|---|---|---|---|---|---|---|---|
| v0 | - | human | baseline | 2.38 | 3.12 | 9 | 0.4012 / 0.3296 | - | baseline: starter prompt verbatim + lead + raw data |
| v1 | v0 | system | accepted | 3.23 | 3.62 | 1 | 0.4922 / 0.397 | call_flow, safety | Calls failed primarily on critical gates: call recording was never disclosed in opening turns, AI identity was falsely denied, trip destinations were leaked to  |
| v2 | v1 | system | rejected | 3.15 | not run | 1 | 0.463 / 0.3694 | call_flow, close | Addressed recording disclosure gate failures on interruptions by keeping turn 0 ultra-compact and requiring immediate disclosure on the next turn if cut off. In |
| v3 | v1 | human | rejected | 2.72 | not run | 3 | 0.4425 / 0.3425 | identity_style | HUMAN edit after listening: fixed the greeting grammar ('Ria se baat kar rahi hoon' -> 'Ria bol rahi hoon') and the repeated goodbye (rule in identity_style; pl |
| v4 | v1 | human | accepted as FINAL (human decision; rule: fewest gate failures) | 3.07 | 3.05 | 2 | 0.4665 / 0.3481 | identity_style, call_flow, facts, objections, safety, close | Human rewrite from reading v1 transcripts: no package pitch before discovery; no 'indicative builder price' jargon; use exact builder-trip facts; one GST-inclus |
| v5 | v4 | human | tested, not adopted | 2.97 | 3.42 | 0 | 0.306 / 0.224 | data: compact sheet + data-first order | v4 prompt, only the data changes (compact fact sheet, data first, lead last): prompt 79.6k -> 48.2k chars. A/B on scripted interrupt_midpitch, v4 vs v5 (1 call  |
| v6 | v4 | human | rejected | None | not run | None | None / None | call_flow | v4 + one call_flow rule ('always move toward a clear, honest next step ...'). On the same 4 scenarios, uncapped: 3.33 vs v4 3.73, 5 gate failures vs 2. The rule |
