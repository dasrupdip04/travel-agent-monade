# Version ledger (every candidate, accepted or not)

| Version | Parent | Author | Status | Dev score | Held-out | Dev gate failures | Cost/min (high / low) | Changed | Why |
|---|---|---|---|---|---|---|---|---|---|
| v0 | - | human | baseline | 2.38 | 3.12 | 9 | 0.4012 / 0.3296 | - | baseline: starter prompt verbatim + lead + raw data |
| v1 | v0 | system | accepted | 3.23 | 3.62 | 1 | 0.4922 / 0.397 | call_flow, safety | Calls failed primarily on critical gates: call recording was never disclosed in opening turns, AI identity was falsely denied, trip destinations were leaked to  |
| v2 | v1 | system | inconclusive | 2.18 | not run | 1 | 0.4711 / 0.3778 | call_flow, close | Addressed recording disclosure gate failures on interruptions by keeping turn 0 ultra-compact and requiring immediate disclosure on the next turn if cut off. In |
