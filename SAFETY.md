# Safety suite (zero Live quota, fake Gemini): `python tests/test_safety_suite.py -v`
All 12 pass (last run 30 s). "Logs" = audio.wav + call.json still written.

| # | Case | Expected | Result |
|---|------|----------|--------|
| 1 | Max call duration (MAX_CALL_SECONDS=2) | outcome `timeout`, logs written | PASS |
| 2 | Idle: connects, sends nothing (MAX_CALLER_SILENCE_S=2) | outcome `caller_silent`, logs | PASS |
| 3 | Concurrency cap (only slot taken) | `end{busy}`, no session opened | PASS |
| 4 | Malformed JSON as first message | closed 1008 | PASS |
| 5 | Malformed JSON mid-call | ignored, call continues, logs | PASS |
| 6 | 300 KB binary frame (>256 KB limit) | connection dropped, logs written | PASS |
| 7 | Invalid start (list, wrong type, no type, null) | closed 1008 | PASS |
| 8 | Path-traversal call_id `../../evil` | sanitised id, nothing outside calls dir | PASS |
| 9 | Injected lead field (prompt-injection text, nested obj, 50 KB string) | clipped/dropped; newlines JSON-escaped inside data | PASS |
| 10 | Silent caller streaming zero-audio | `caller_silent` after limit, logs | PASS |
| 11 | Per-IP rate limit | second call over limit refused | PASS |
| 12 | Cost cap arithmetic (list-price) | large usage priced above cap | PASS |

Also covered by earlier tests: payment-link guard, one link per call, DNC forces hang-up (`test_safety.py`), mid-call connection kill (`test_midcall_kill.py`).
