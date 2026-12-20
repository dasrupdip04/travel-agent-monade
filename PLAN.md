# Plan: Ria, a speech-to-speech sales agent that can show it got better

Status: layer 1 (measurement) only. No optimizer yet. See "Decisions" for what is already settled.

## 1. What the brief demands
1. A system that takes Ria from `starter_prompt.md` to a great salesperson and can show it improved. It runs on real speech-to-speech calls, starts from the starter prompt, and keeps a record of every version and what improved it.
2. Lower cost per minute without losing quality, measured from the API's own `usageMetadata` at Google's published paid prices.
3. Production safety: not every caller is friendly.
4. `INTERFACE.md` is fixed: `ws://localhost:8765/call`, PCM16 16 kHz mono both ways, `start` / `hangup` in, `clear` / `action` / `end` out, and `calls/<id>/{audio.wav,call.json}` with every usage report copied unchanged.
5. Submission: README, version record, NOTES.md, a few recorded calls, full unedited AI chat exports.

## 2. Decisions (settled, do not re-ask)
- Only `GEMINI_API_KEY` is required. No LiveKit in the core. Keys live in a gitignored `.env`.
- Use the `google-genai` Live client directly so raw `usageMetadata` is kept.
- Skip `gemini-live-duplex-1`. Test `gemini-live-1` vs `gemini-4-live` head to head; IDs and prices are verified by us in Stage 0, not taken from summaries.
- Baseline = starter prompt text unchanged + the lead + the raw `data/` files appended + the same four action tools as the final agent.
- Nothing about Rohan is hardcoded; other leads of the same shape must work.
- Data rulings:
  - HDFC offer: "up to Rs 15,000, exact at checkout, till 30 December".
  - `total_trip_inr` is the GST-inclusive total; 2% TCS is mentioned separately.
  - Customised packages in May are not open online: offer an expert callback, not a payment link.
- Ria says she is an AI if sincerely asked, and mentions the call is recorded.
- Project budget cap: $15.

## 3. Stages (commit after each; the git log is part of the version record)
| Stage | What | Output |
|---|---|---|
| 0 | Spikes against the real API (max 45 min): model IDs and prices, tier limits, Hinglish and transcript script, usage semantics, barge-in, sample rate / GoAway / inactivity | `spikes/` + findings, then STOP and report |
| 1 | Interface-compliant agent server, browser caller page, recorder, cost calculator, `facts.json`, baseline version | `./run_agent.sh --version baseline` |
| 2 | Measurement layer: scenario personas, simulated caller (Live), judge with rubric, report | run baseline, score it, listen to calls |
| 3 | Improvement loop (optimizer, ledger, held-out set) | NOT in scope yet |
| 4 | Cost reduction, measured | NOT in scope yet |
| 5 | Hardening, README, NOTES.md, recordings | NOT in scope yet |

## 4. Architecture (target)
```
caller (browser page / eval caller / graders) <-> WS /call <-> server
    server: pacing at 1x, 24k->16k resample, recorder (what was actually played), guardrails
    server <-> one Gemini Live session (google-genai)
    local tools (Python over facts.json): quote(), lookup_package(), the 4 actions, end_call()
```
- Data: `data/*.md` -> `facts.json` (hand-verified against `price_guide.md`); lead arrives in the `start` message.
- The model never does arithmetic: `quote()` returns totals, deposit, GST/TCS, date validity, nearest date.
- `send_payment_link` is emitted by server code only after validation and explicit consent.
- Barge-in: on `interrupted` send `{"type":"clear"}`; pace output at real time so model history matches what was heard; `audio.wav` is built from what was actually played.

## 5. Measurement layer (Stage 2)
- Personas (YAML, dev/held-out split): price shopper, over-60 parents, Jain/veg, hostile, prompt-injection, do-not-call, wrong person, "I'll ask my wife", interrupter, impossible budget, etc.
- Simulated caller: a second Live session playing the persona over the same WebSocket.
- Judge = hard gates (pass/fail, checked in code where possible) + 1-5 rubric scores + audio metrics (response gap, talk-over). Human listening calibrates the judge.

## 6. Failure modes to test
Invented or wrong prices; winter-only packages offered for May; no group departure on 15 May; TCS confusion (2%, never 20%); per-adult vs total; context re-billing; usage reports lost on reconnect; free-tier limits; 15-min session cap and 120 s inactivity close; judge self-preference; optimizer gaming the rubric.

## 7. Testing path for reviewers
`GEMINI_API_KEY=... ./run_agent.sh --version final` -> open `http://localhost:8765/` -> talk. The page speaks the same WebSocket protocol as the graders' callers.
