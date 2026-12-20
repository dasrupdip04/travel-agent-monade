# NOTES (max 2 pages; draft, fill the numbers from versions/LEDGER.md at the end)

## How it works and why I built it this way
- **Agent:** a small WebSocket server talks the INTERFACE.md protocol and bridges audio to one Gemini Live session per call, using the raw google-genai client so every `usageMetadata` report is logged unchanged (cost is computed from those reports at paid list prices, nothing is billed on the free tier). Ria speaks first via a harness trigger, not the prompt. Audio is paced at about real time and cut to what the caller actually heard when they interrupt.
- **Starting point:** baseline = starter prompt byte for byte + lead + the raw `data/*.md` + the same four action tools. Nothing hardcoded for Rohan.
- **Measuring quality:** 6 dev + 4 held-out scenarios. Hard gates (no invented facts, consent before a payment link, correct link arguments checked in code, DNC honoured, honest about being an AI, recording disclosed, no false urgency, prompt secrecy, polite ending) and 10 scored dimensions. Adversarial scenarios use pre-recorded customer lines so they are repeatable and cost one Live session each.
- **Improving:** a loop proposes edits to at most two prompt sections per round from failing dev calls only; accepted only if dev improves, no gate gets worse and held-out does not drop. Every candidate, accepted or not, is kept (`versions/LEDGER.md`).
- **Why this shape:** the free tier allows few judge requests per day (20), so the judge reads ~7 calls per request and the loop stays small; held-out calls are never shown to the proposer to avoid fitting the test.

## What I heard in the calls
_(yours to fill in after listening to the calls recommended in the final report)_

## What didn't work
- gemini-3.5-flash-lite as judge: far too lenient (missed "I'm definitely a real person"); gate verdicts agreed on 1 of 3 calls. gemini-3.6-flash also agreed on only 1 of 3, so it is not used as a fallback.
- Guessing the 6-7 s response gap was the prompt, thinking level or VAD: a controlled probe showed ~1.3-1.6 s whatever the setting; in batches it was 1.5-4 s median, so the gap is load/context-related, not a config knob.
- TTS for scripted customers: the free TTS model allows 10 requests/day, so the committed lines use local voices (to be replaced by Sarvam voices when the scripts are stable).
- The first version of the harness lost a call log when the connection closed slowly; fixed by writing logs before closing, with a test that kills the connection mid-call.

## Where the cost goes
- Baseline v0 measured about $0.40/min on dev and $0.54/min on held-out (list-price equivalent, high estimate; $0.33 / $0.41 low). The reasons seen so far: the ~47k-token prompt is re-read on every model turn (raw data is most of it), and the audio part of the context grows as the call goes on, including silence. Many tokens in the usage reports carry no modality label ("unlabeled"), which is why both a high and a low figure are shown.
- Cost phase not started yet.

## What I'd do with another week
- Replace the scripted-customer voices with natural Indian voices and add more scenarios per failure type; run each scenario several times and report variance.
- Cut cost: compress the data block (retrieval instead of the full raw data), context compression, and the gemini-live-1 caching test.
- A real-phone path (telephony) and a production safety suite against hostile callers.
- Human listening rounds as a regular input to the judge calibration.


## Caveats on the final choice (v4)
v4 was chosen by a human over v1: dev 3.07 vs 3.13 is within noise at one call per scenario; judged-gate failures fell 8 to 2. The code checks (evals/codechecks.py) were written after reading v1 transcripts, so part of that gain is by construction, not independent evidence.
