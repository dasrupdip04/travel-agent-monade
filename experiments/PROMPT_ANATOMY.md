# How Ria's knowledge is given to the model (and where the cost comes from)

There is **no retrieval and no tool lookup**. Everything Ria may say is pasted into one system prompt when the call starts. The model re-reads that whole prompt on every turn, so prompt size is multiplied by the number of turns.

## Assembly order (`agent/prompt.py`; exact text of one call: `experiments/assembled_prompt_final_rohan.txt`)
1. **Prompt sections** from `versions/<v>/prompt/*.md` in the order identity_style, call_flow, facts, objections, safety, close (only non-empty ones; v1 has identity_style, call_flow, safety). Non-first sections get a `## Title` heading.
2. `Customer details:` then the lead as indented JSON (`data/lead.json`: first name, source, call time, builder trip, travellers, preferences, the builder's auto-picked flights/hotels/activities, budget).
3. `Package information:` then **every `data/*.md` file raw**, alphabetical, each as `### <filename>` followed by the file as written.

The data is not summarised or structured. Raw style of `package_details.md` (one of 10 package blocks): `## 4. Europe for All - Summer 2027 (GROUP)`, `- **Exact name:** ...`, `- **Price:** ₹2,18,600 starting price per adult ...`, `- **Departure dates & prices, from MUMBAI (per adult, all "Available"):**` then a bullet per month/date, then itinerary days, inclusions, exclusions, payment terms, cancellation.

## Size (final prompt, Rohan's lead): 76,812 chars, about 19k tokens by chars/4
| Part | chars | share |
|---|---|---|
| `package_details.md` (10 packages + comparison table + policies) | 59,470 | **77.4%** |
| `custom_trip_builder_flow.md` | 5,105 | 6.6% |
| `paris_swiss_package_listing.md` | 4,925 | 6.4% |
| prompt sections (v1) | 3,101 | 4.0% |
| lead JSON | 1,333 | 1.7% |
| `price_guide.md`, `flight_fares_15dec.md`, `company_facts.md` | 2,679 | 3.5% |

Each of the 10 packages is 4-8k chars. A typical lead needs 2-3 of them plus the comparison table and the payment/cancellation facts; two are winter-only, one is a Gujarati special, three are customised (not bookable online for May).

## What the usage logs say (v1 rohan_honeymoon, gemini-4-live)
- `promptTokenCount` per model turn: 47.8k, 48.6k, 49.6k, 51.7k, 53.0k, 54.2k. The labeled TEXT part is ~23.2k (the prompt); the rest is audio history (grows every turn) plus **unlabeled** tokens (about 25k that Google does not attribute to a modality; priced at the audio rate in `cost_usd`, at the text rate in `cost_usd_low`).
- **gemini-4-live does report `cachedContentTokenCount`**: 0 on the first turn, then 20,480 and later 24,576 (implicit caching of the stable prefix, in blocks). This corrects an earlier note that said none was seen on 4-live. Our price table has no cached price for 4-live (only gemini-live-1 lists one), so our cost numbers give no discount for these tokens; the real charge may be lower. Check Google's price page / a billed run to confirm.
- Whole call: 140.6k labeled text prompt tokens, 7.3k audio prompt tokens, 46.4k unlabeled, 110.6k cached, 5.7k response tokens (2.2k audio). The prompt is paid again every turn.

## Ideas for the cost phase (cheapest first; none tried yet)
1. **Order for caching:** implicit caching matches a stable PREFIX. Today the lead JSON sits before the 77k-char data block, so the part identical across calls ends at the lead. Put sections and the data first and the lead last.
2. **Shrink `package_details.md`:** drop winter and customised packages for May leads and the day-by-day itineraries; keep per package: name, type, Mumbai departure dates + prices, inclusion highlights, exclusions, payment terms. Likely 59k to under 20k chars.
3. **Pick packages per lead in code:** paste only the 2-4 packages that match budget/dates/travellers plus a fixed facts block and the one-line comparison table, so a mid-call pivot is still covered.
4. **Tool instead of paste:** `get_package(name)` returns a block on demand (adds a round trip, so measure the response gap).
5. **Do not send silence:** `forward_silence=false` cuts audio tokens (history grows even in silence); check turn detection still works.
6. Context compression for long calls; thinking level low (thoughts are only ~65-120 tokens per turn, small win).
7. **gemini-live-1** has an explicit cached price (text 0.0375 vs 0.75 per 1M): test reserved for after its quota resets.
