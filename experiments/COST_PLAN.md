# Cost phase (steps 0-2 done with zero Live quota; step 3 waits for quota)

## Step 0: where the money goes, per bucket (all recorded calls, total $ / total minutes)
See `experiments/COST_TABLE.txt` (`python tools/cost_table.py`). Three pricing rules:
- **legacy** (what `cost_usd` stored until now): cached tokens priced at the AUDIO-in rate ($3.00/M). A cached prefix is text, so this overstates.
- **conservative** (new `cost_variants.conservative` in call.json): cached tokens at the TEXT-in rate ($0.75/M), no cache discount; other unlabeled prompt tokens still at the audio rate.
- **published_cache**: cached tokens at Google's published cached price for that exact model, only where one exists. Only gemini-live-1 lists one (text 0.0375/M); gemini-4-live has none published, so for 4-live it equals conservative. Source of prices: https://aistudio.google.com/docs/pricing (snapshot in `agent/pricing.json`).

| Version (recorded calls) | minutes | legacy $/min | conservative $/min |
|---|---|---|---|
| v0 (10 calls) | 14.0 | 0.409 | 0.249 |
| v1 (10 calls) | 14.9 | 0.480 | 0.286 |

Worked example (v1 rohan_honeymoon): legacy $0.669, conservative $0.420 (-37%). All versions move together, so version comparisons stay fair; absolute numbers change. A reviewer recomputing may choose their own rule; both are logged.

Bucket view (v1, all 10 calls): text prompt $1.00, audio prompt $0.19, unlabeled-not-cached $1.55, cached $0.97 (conservative) vs $3.86 (legacy), response $0.56. Audio itself is a small part; the repeated prompt dominates.

## Step 1-2: smaller, cache-friendlier prompt (opt-in config, no change to existing versions)
- `prompt_order: "data_first"`: sections, then data, then the lead last (stable prefix first). The Rohan-specific "lead's trip" part of `custom_trip_builder_flow.md` moves to the end of the data with a note to use it only if it matches the customer details.
- `data_dir: "data_compact"`: built by `tools/build_compact_data.py` from `data/` (committed output). Kept verbatim: all prices and Mumbai dates, inclusions/exclusions, meals, visa/insurance, payment and cancellation tables, GST/TCS, price guide, flight fares, offers and the "not shown, don't promise" markers. Dropped: day-by-day itineraries, hotel lists, transfer lists, winter/private packages (one line each), company history/store list/forex detail, the 44-row listing file. Added: one scene line per package built from its own itinerary.
- Size: data files 72,179 -> 40,702 chars (-44%); `package_details.md` 59,470 -> 32,918. The whole v1/v4 prompt goes 76.9k -> 45.4k chars (-41%). My earlier guess of ~20k was too low because I kept the verbatim inclusion/exclusion/payment text as planned; a harder cut is possible (day-less group blocks are ~2.5k each) but each cut risks a fact Ria needs.
- Zero-quota guard: `python tools/check_compact.py` confirms every May price/date used by the payment checks and the fact markers (1,00,000, 3,000, GST, TCS, HDFC, EMI, Holiday Pe Holiday, price-guide totals) are still present. It passes.
- Version **v5** = v4 prompt unchanged + these two data options (data-only change). Status: untested.

## Step 3 plan (needs Live quota; not run)
Today's key already used ~18 gemini-4-live sessions. Plan for the next quota window, `--quick` style:
1. One A/B pair on the same scripted caller (`interrupt_midpitch`, scripted so no customer session): v4 vs v5, 2 agent sessions, no judge needed; compare tokens/turn (`promptTokenCount`, cached) and cost per minute.
2. If tokens fall as expected: v5 quick dev (3 scenarios: rohan_honeymoon, dnc_request, interrupt_greeting) = 3 agent + 1 customer session + 1 judge request; compare with v4's same three. Held-out (2 scenarios in quick) only if dev is within noise and no gate worse.
3. gemini-live-1 cost comparison only after its quota resets (about 13:30 IST), 1-2 sessions.
Total about 5-7 agent sessions + 1 customer session + 1-2 judge requests.

## Not doing (as agreed)
Lookup tools, per-lead package selection, dropping caller silence, lower thinking level, context compression. The double-goodbye fix already removes extra model turns on every call; its saving is a harness saving, not a data saving, and is credited separately.

## Corrections to earlier notes
European Dhamaka does have May departures (9, 23, 30 May at Rs 1,99,391). EMI appears only as a "Low-cost EMI" homepage banner with no terms: Ria may say "EMI ka option hai, terms expert batayega" and must not promise rates or approval (the code check now allows exactly that and flags promises).
