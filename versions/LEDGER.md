# Version ledger (every candidate, accepted or not)

| Version | Parent | Author | Status | Dev score | Held-out | Dev gate failures | Cost/min (high / low) | Changed | Why |
|---|---|---|---|---|---|---|---|---|---|
| v0 | - | human | baseline | 2.38 | 3.12 | 9 | 0.4012 / 0.3296 | - | baseline: starter prompt verbatim + lead + raw data |
| v1 | v0 | system | accepted | 3.23 | 3.62 | 1 | 0.4922 / 0.397 | call_flow, safety | Calls failed primarily on critical gates: call recording was never disclosed in opening turns, AI identity was falsely denied, trip destinations were leaked to  |
| v2 | v1 | system | rejected | 3.15 | not run | 1 | 0.463 / 0.3694 | call_flow, close | Addressed recording disclosure gate failures on interruptions by keeping turn 0 ultra-compact and requiring immediate disclosure on the next turn if cut off. In |
| v3 | v1 | human | rejected | 2.72 | not run | 3 | 0.4425 / 0.3425 | identity_style | HUMAN edit after listening: fixed the greeting grammar ('Ria se baat kar rahi hoon' -> 'Ria bol rahi hoon') and the repeated goodbye (rule in identity_style; pl |
| v4 | v1 | human | accepted (human decision) | 3.07 | not run | 2 | 0.4665 / 0.3481 | identity_style, call_flow, facts, objections, safety, close | Human rewrite from reading v1 transcripts: no package pitch before discovery; no 'indicative builder price' jargon; use exact builder-trip facts; one GST-inclus |
| v5 | v4 | human | untested | None | not run | None | None / None | data: compact sheet + data-first order | Cost phase: v4 prompt, only data changes (prompt 76.9k -> ~45k chars). Not tested yet (live quota). |
