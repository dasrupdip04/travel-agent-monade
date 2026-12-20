# Ria: Thomas Cook voice sales agent

A speech-to-speech phone agent (Gemini Live) that calls a lead, sells a Europe package honestly, and can be improved by an automatic loop.
**Only `GEMINI_API_KEY` is required.** Everything else is optional.

## 0. Setup (once)
```bash
cp .env.example .env        # then put your key in .env:  GEMINI_API_KEY=...   (or just export it in the shell)
```
Python 3.10+ is needed. `run_agent.sh` and `improve.sh` create `.venv` and install pinned dependencies on first run.

## 1. Start the final agent
```bash
GEMINI_API_KEY=... ./run_agent.sh --version final
```
- Speaks the INTERFACE.md protocol on `ws://localhost:8765/call` (16 kHz mono PCM16 both ways).
- Open **http://localhost:8765/** to talk to Ria from the browser (mic). Ria greets first, about a second after the call connects.
- Every call writes `calls/<call_id>/audio.wav` (stereo: left = caller, right = Ria as heard) and `calls/<call_id>/call.json` (transcript, events, every raw usage report, `cost_usd`).
- `final` = v4 prompt + code-validated payment links (see `versions/LEDGER.md`). On startup it prints the effective limits (12-minute wrap-up, 20-minute hard stop, idle timeout, cost cap OFF unless `MAX_CALL_COST_USD` is set).
- Reference calls (uncapped, final prompt, plus one manual browser call): `RECORDINGS.md` and `recorded_calls/` (mp3 + call.json).

## 2. Start the baseline (the starter prompt, unchanged)
```bash
GEMINI_API_KEY=... ./run_agent.sh --version baseline
```
Same server, same four action tools; the prompt is `starter_prompt.md` byte for byte, plus the lead and the raw `data/*.md` files.

## 3. Run the improvement system from the starter prompt
```bash
GEMINI_API_KEY=... ./improve.sh --rounds 2                 # full: 6 dev + 4 held-out scenarios per candidate
GEMINI_API_KEY=... ./improve.sh --rounds 2 --quick         # 3 dev + 2 held-out scenarios per candidate
GEMINI_API_KEY=... ./improve.sh --rounds 3 --max-calls 30  # stop before exceeding 30 agent calls
GEMINI_API_KEY=... ./improve.sh --rebaseline               # re-measure v0 on your key instead of reusing versions/v0/results_*.json
```
It prints its estimated Live-session / request use first, then each round: the proposed change, the dev score, the held-out score, ACCEPTED or REJECTED and why.
Results land in `versions/vN/` (prompt, config, diff, rationale, author, scores, cost per minute, compressed recordings) and `versions/LEDGER.md`. At the end `versions/final` points at the best accepted version.

The rules it follows are written at the top of `evals/improve.py`: two prompt sections per round at most; the proposer sees only failing dev calls; a candidate is accepted only if dev improves, no dev gate gets worse, and held-out does not drop.

### What the free-tier quota means for you
On a free key limits are per model and per day (they reset at midnight Pacific = 13:30 IST). What we measured on our key:

| Model | Used for | Free limit |
|---|---|---|
| `gemini-4-live` | Ria | docs: 65k tokens/min, no request/day cap set. **Observed: a 1011 quota error after ~25 Live sessions in one day** |
| `gemini-3.8-live` | live simulated customers (3 of the 6 dev scenarios) | not published; same ~25 sessions/day cap observed |
| `gemini-3.8-flash` | judge + optimizer | **20 requests/day** (and 5/min). One round uses about 3 requests |
| `gemini-3.8-flash-tts` | not needed (scripted-customer wavs are committed) | 10 requests/day |
| `gemini-live-1` | cost experiments only | 20 sessions/day |

So a fresh free key supports about 2 full rounds a day (about 10 agent sessions + 3 customer sessions each); `--quick` about doubles that. Use `--max-calls`. The loop stops at `--max-calls`, or cleanly at a daily-quota error, and never retries a daily-quota 429. Your own account may have different limits; the first lines printed are an estimate, check them against your quota page.

## Optional keys (nothing breaks without them)
| Variable | Purpose |
|---|---|
| `JUDGE_MODEL`, `OPTIMIZER_MODEL`, `SIM_CALLER_MODEL`, `LIVE_MODEL_CHAIN` | override models (see `.env.example`) |
| `SARVAM_API_KEY` | only for regenerating the scripted customer wavs with Indian voices (`tools/record_scripts.py`); never used in a call and never needed to run anything |
| `MAX_CONCURRENT_CALLS`, `WRAPUP_SECONDS`, `MAX_CALL_SECONDS`, `MAX_CALLER_SILENCE_S`, `MAX_CALL_COST_USD`, `EVAL_PARALLEL_CALLS` | safety and speed limits (defaults below; `MAX_CALL_COST_USD` is off unless you set it) |

## Production guards (no extra keys)
Server-level, every version: max concurrent calls, per-IP rate limit (`MAX_CALLS_PER_IP_PER_HOUR`), call length (see below), hang-up after `MAX_CALLER_SILENCE_S` (default 90 s) of caller silence, an optional running cost cap (`MAX_CALL_COST_USD`, **off by default**; it uses the conservative list-price figure), oversized/odd frames ignored, lead fields size-capped (treated as data). `final` also validates payment links in code (right package/date/deposit/total, one per call) and hangs up after a do-not-call. Baseline has none of the action guards on purpose.

**Call length.** At 12 minutes (`WRAPUP_SECONDS`, default 720) the agent asks Ria to say the next step in one sentence and end the call (outcome `time_limit`); hard stop at 20 minutes (`MAX_CALL_SECONDS`, default 1200; outcome `timeout`). Evals are never cut: their calls are far shorter.

**Provider quota.** If Gemini answers with a quota/rate-limit error (RESOURCE_EXHAUSTED, 429, 1011) the call ends cleanly with outcome `provider_quota_exhausted` (a short apology is played). The server log and `call.json` events say "Gemini API quota exhausted (free tier limit)". The evals and the improvement loop treat these calls as inconclusive, never as a low score.

**Other outcomes** in `end` and `call.json`: `booked`, `callback`, `caller_hangup`, `do_not_call`, `not_interested`, `caller_silent`, `time_limit`, `timeout`, `cost_limit`, `provider_quota_exhausted`, `error_no_model_available`, `error_gemini_disconnect`.

## Cost: one rule everywhere
Cost per minute = **total dollars / total call minutes**, from the raw `usageMetadata` in each call.json at Google's paid list prices (never billed to anyone on the free tier). Headline = *conservative*: cached tokens are priced at the text rate (no cache discount). The older `cost_usd` field in call.json prices cached tokens at the audio rate and overstates; it is kept for transparency and labelled *legacy*. Recompute any of it yourself: `python tools/recompute_cost.py` (default: every archived call in `versions/*/recordings`; prints per version calls, minutes, total $, $/min conservative and legacy, and checks each call against its stored figure). `python tools/cost_table.py` adds the per-bucket breakdown.

## Tests (no API calls)
```bash
for t in tests/test_*.py; do .venv/bin/python $t; done
```
Covers `tests/test_safety_suite.py` (15 cases, results in `SAFETY.md`), transliteration, audio playout/barge-in truncation, GoAway reconnect, model fallback, pricing/prompt build and "connection killed mid-call still writes audio.wav and call.json".

## Where to look next
`ARCHITECTURE.md` (map of the code and how-to recipes), `NOTES.md` (design notes), `versions/LEDGER.md` (every version), `QUOTA.md` (free-tier usage), `experiments/LATENCY.md`.
