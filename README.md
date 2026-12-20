# Ria: speech-to-speech sales agent (work in progress)

Status: Stage 1 (agent + baseline) done; Stage 2 (measurement) in progress. `final` is currently a **placeholder identical to baseline**;
the improvement loop and cost work come later. See `PLAN.md`, `spikes/FINDINGS.md`, `TIMELOG.md`, `SPEND.md`.

## Run the agent
```bash
GEMINI_API_KEY=... ./run_agent.sh --version final      # or --version baseline
```
Creates `.venv`, installs pinned dependencies, listens on `ws://localhost:8765/call` (INTERFACE.md). Open **http://localhost:8765/** to talk to
Ria in your browser (headphones recommended). Needs Python >= 3.10 on macOS/Linux. Only `GEMINI_API_KEY` is required.
Optional: `LIVE_MODEL_CHAIN=gemini-4-live,gemini-3.8-live` to skip `gemini-live-1` (e.g. while its free-tier daily quota is used up).

## What is in a version
`versions/<name>/config.json` + `prompt.md`. `baseline` = the starter prompt byte-for-byte + the lead + the raw `data/*.md` files appended + the four
interface actions (plus `end_call`, needed to end a call). Model chain `gemini-live-1 > gemini-4-live > gemini-3.8-live`, API defaults otherwise.

## Call logs
`calls/<call_id>/audio.wav` (stereo 16 kHz, left caller, right Ria *as heard*: truncated when the caller interrupts) and `call.json`
(transcript with `text_raw` = exactly what the API returned and `text` = local Roman Hinglish, events, raw `usage` reports as sent by the API
(wire/camelCase names), `cost_usd` (unlabeled tokens at the audio rate) and `cost_usd_low` (at the text rate), `cost_detail`).

## Tests
```bash
for t in tests/test_*.py; do .venv/bin/python $t; done           # unit tests: numbers/translit, playout, GoAway + model fallback, pricing, prompt integrity
.venv/bin/python tools/test_caller.py --wav tests/caller_hello.wav --call-id demo --tail 20   # live conformance call (needs the agent running)
.venv/bin/python tools/validate_call.py calls/demo                                            # INTERFACE.md log checks
```
