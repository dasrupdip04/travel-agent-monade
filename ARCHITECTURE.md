# Architecture: a map for someone who has not seen the code

## Folders
| Path | What it is |
|---|---|
| `BRIEF.md`, `INTERFACE.md`, `starter_prompt.md`, `data/` | the original assignment files (do not edit). `data/*.md` is the only source of facts; `data/lead.json` is Rohan's lead |
| `run_agent.sh` | starts the agent server for a version |
| `improve.sh` | starts the improvement loop (`evals/improve.py`) |
| `agent/` | the voice agent (server, per-call logic, Gemini link, audio, pricing) |
| `versions/` | every prompt/config version: `baseline/`, `v0/`, `v1/`..., `final/` (pointer), `LEDGER.md/.jsonl` |
| `evals/` | scenarios, scripted + live callers, judge, code checks, metrics, optimizer |
| `web/index.html` | browser caller page served at `/` |
| `tools/` | `validate_call.py` (checks a call folder against INTERFACE.md), `quota.py` (builds QUOTA.md), `record_scripts.py`, `test_caller.py` |
| `tests/` | offline tests with a fake Gemini |
| `spikes/`, `experiments/` | early API probes (`spikes/FINDINGS.md`) and the latency experiment |
| `calls/`, `runs/` | outputs (gitignored): live calls, evaluation runs |

## How one call flows
1. `agent/server.py` accepts `ws://.../call`; first message must be `start{call_id, lead}`. A semaphore caps concurrent calls.
2. `agent/call.py` (`Call`) builds the system prompt (`agent/prompt.py`: prompt sections + lead JSON + raw `data/*.md`), opens a Gemini Live session through `agent/link.py` (`GeminiLink`: model fallback chain gemini-live-1 > gemini-4-live > gemini-3.8-live, session resumption, reconnect on GoAway), and records the caller's audio immediately.
3. About 1 s after the start message the harness sends a text trigger "[Call connected. Greet the customer now.]" so Ria speaks first (config `greet_trigger_s`; not part of the prompt).
4. Caller audio (16 kHz) is forwarded to Gemini. Gemini's audio (24 kHz) is downsampled to 16 kHz and paced by `agent/playout.py` at about real time. The right channel of `audio.wav` is what was actually played.
5. When the caller speaks over Ria, Gemini sends `interrupted`: we drop the queue, send `clear` to the caller, and cut the transcript turn to what was heard.
6. Tool calls (`agent/tools.py`) become `action` messages on the wire: `send_payment_link`, `send_whatsapp_details`, `request_callback`, `mark_do_not_call`; `end_call` ends the call with an `end{outcome}`.
7. `finalize()` writes `audio.wav` and `call.json` first, then closes sockets. It also runs on a dropped connection (tested).
8. Cost: `agent/pricing.py` + `agent/pricing.json` turn each raw `usageMetadata` report into dollars at Google's paid list prices (audio vs text tokens, labeled vs unlabeled remainder). `call.json` has `cost_usd` (unlabeled tokens priced at the audio rate) and `cost_usd_low` (at text rate). Evals report cost per minute from these.

## Where the prompt lives
`versions/<v>/prompt/<section>.md`, sections in this order: `identity_style`, `call_flow`, `facts`, `objections`, `safety`, `close` (`agent/prompt.py:SECTIONS`). Then comes "Customer details" (the lead) and the raw data block, appended automatically and never edited by the optimizer. `versions/v0/prompt/identity_style.md` is the starter prompt verbatim. `versions/<v>/config.json` holds voice, thinking level, VAD settings, model chain; it `extends` `baseline` (`versions/baseline/config.json`).

## Judge and optimizer
- Scenarios: `evals/personas.yaml` (live simulated customers on gemini-3.8-live) and `evals/scripted.yaml` (pre-recorded customer lines in `evals/audio/<id>/<n>.wav`, replayed by `evals/scripted_caller.py`; includes two barge-in scenarios). Each has a `split`: dev, heldout or extra.
- `evals/run_eval.py` runs the calls, computes objective metrics (`metrics.py`), code checks (`codechecks.py`: payment-link arguments against a truth table, expected actions, barge-in), then asks the judge once per ~7 calls (`judge.py`, batched, temperature 0, quotes evidence per gate/dimension). Gates and dimensions are defined in `evals/rubric.yaml`.
- `evals/improve.py`: the proposer (OPTIMIZER_MODEL) reads only failing dev calls plus the judge's evidence, changes at most two prompt sections and optionally thinking level / VAD settings; the candidate is evaluated on dev, then on held-out only if dev improved; accept/reject rules are at the top of the file. Every candidate is recorded in `versions/vN/` and `versions/LEDGER.md`.

## Recipes: how to change X
Restart after any change: stop the server (Ctrl-C) and run `./run_agent.sh --version <v>` again. Edit a copy so history stays honest: `cp -r versions/vN versions/v_live` then edit `versions/v_live/...` and run with `--version v_live` (its `config.json` must have `"name": "v_live"`).

- **Change a prompt rule:** edit the right section file, e.g. `versions/final/...` is only a pointer, so edit the real version it points to (see `versions/final/config.json`, e.g. `versions/v2/prompt/safety.md`). Save, restart. Check with the browser page.
- **Change the voice:** `"voice": "Sulafat"` in the version's `config.json` (or the baseline's). Voice samples: `samples/ria_voice_*.wav`. Any Gemini prebuilt voice name works. Restart.
- **Change a price / payment rule:** two places. (1) What Ria says comes from the data and prompt: the numbers are in `data/*.md`; the business rulings (deposit = travellers x Rs 1,03,000, total GST-inclusive, 2% TCS extra, customised May packages get a callback not a link) are in the prompt sections and in `evals/improve.py` (`RULINGS`). (2) What the judge accepts as correct is code: `evals/codechecks.py` (`DEPOSIT_PER_PERSON`, `GST`, the `PACKAGES` date/price table). Change both or evals will disagree with the agent. A hard block in the live agent itself (reject a bad link) goes in `agent/tools.py` where the action is executed.
- **Add a persona (live customer):** append an entry to `evals/personas.yaml` with `id`, `split`, `lead_overrides`, `persona` text (what the customer is like and when to hang up). Test: `./.venv/bin/python -m evals.run_eval --version final --scenarios <id>`.
- **Add a scripted scenario:** add it to `evals/scripted.yaml` with `steps` (text, optional `mode: interrupt` + `after_agent_s`) and an `expect` block, then record the lines: `LOCAL_TTS=1 python tools/record_scripts.py <id>` (macOS voices) or the Sarvam path later. Commit the wavs.
- **Change what counts as good:** edit `evals/rubric.yaml` (gates/dimensions). Judge scores from before are then not comparable; use `--rebaseline`.
- **Change timing (interruptions, silences):** `vad_end_sensitivity`, `vad_silence_ms`, `thinking_level` in `config.json`; Ria's playout lead is `playout_lead_s`.
