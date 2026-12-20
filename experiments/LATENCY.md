# Response-gap experiment (20 Dec, gemini-4-live, same scripted 3-line call, 1 session per variant)

Gap = caller stops talking -> Ria starts talking (from the stereo recording). Scripted caller (pre-recorded lines), so the caller adds no delay.

| Variant | Prompt tokens (1st report) | Greeting starts | Gap median / p90 |
|---|---|---|---|
| a. baseline defaults | 46,623 | 3.0 s | 1.30 / 1.40 s |
| b. thinking_level=low | 22,474* | 2.6 s | 1.58 / 1.63 s |
| c. VAD end sensitivity high + 300 ms silence | 46,623 | 2.5 s | 1.42 / 1.53 s |
| d. raw data removed from prompt (small prompt) | 3,031 | 2.4 s | 1.28 / 1.31 s |

(*the reported prompt-token count varies between sessions for the same prompt: the unlabeled-token gap, see spikes/FINDINGS.md.)

**Conclusion.** None of thinking level, VAD end-of-speech settings or prompt size moves the gap (1.3-1.6 s in all four; n=3 per variant, so differences under ~0.3 s are noise).
The 6-7 s median seen in the first smoke runs was NOT the agent's configuration: those runs used a live simulated customer (a second Live model) and two calls in parallel on a busy API
(503 "high demand" was frequent that day). The most likely cause is the simulated customer's own end-of-turn behaviour/bursty audio plus API load, not Ria. Not proven separately; the v0 batch reports
the gap for scripted and live-customer calls side by side, which will confirm or refute it.

## Addendum: same agent inside the v0 dev batch (2 calls in parallel, 7 calls, 3 of them scripted)
Median gap per call: 1.5 / 1.9 / 2.4 / 2.6 / 2.9 / 3.0 / 4.1 s; p90 4.3-6.9 s. Scripted calls too (dnc_request 4.1 s median, 5 turns, one tool call), so the live simulated customer is **not** the main cause
(this corrects the guess above). Alone, in a 3-turn probe, the same agent answers in ~1.3 s whatever the thinking/VAD/prompt settings. What differs in a batch: two calls at once, longer context (47k-token prompt re-read
every turn plus growing audio), tool-call round trips, and API load at that moment. Not isolated further (each extra probe costs a free-tier session). Honest summary: config knobs do not help; the gap is variable
server-side latency that gets worse with context length / load. Mitigation to try in the improvement loop: smaller prompt (raw data block is ~75% of the prompt tokens) rather than thinking/VAD knobs.
