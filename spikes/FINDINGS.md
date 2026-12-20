# Stage 0 findings (20 Dec 2026, google-genai 3.12.0, API version v1beta)

Scripts: `spikes/s1*.py` models, `s2*.py` limits, `s3_call.py` 5-turn call, `s3b_script.py` script test,
`s5_bargein.py` barge-in, `s6_inactivity.py`. Raw logs and Ria's audio in `spikes/out/`.
All audio-call spikes ran on `gemini-4-live`; `gemini-live-1` hit its daily quota (see 2) and must be re-run.

## 1. Models and prices (confirmed by us)
- SDK default API version is `v1`: Live models 404 there. **Use `http_options=HttpOptions(api_version="v1beta")`.**
- Live connect succeeded on: `gemini-live-1`, `gemini-4-live`, `gemini-3.8-live`, `gemini-3.1-flash-live-preview`,
  `gemini-2.5-flash-native-audio-preview-12-2025` (legacy, shuts down 31 Mar 2027). `models.list` (v1beta) shows 75 models;
  `gemini-live-1` and `gemini-live-duplex-1` list empty supported_actions but still connect.
- Prices, read from https://aistudio.google.com/docs/pricing (raw markdown, fetched directly), paid tier per 1M tokens:
  - `gemini-live-1`: text in $0.75 / audio in $3.00 (~$0.005/min) / out text $4.50 / audio out $12.00 (~$0.018/min), thinking billed as output.
    **Implicit caching only: $0.0375 text, $0.15 audio** (95% off).
  - `gemini-4-live`, `gemini-3.8-live`, `gemini-3.1-flash-live-preview`: same rates, no caching row.
  - Text models for judge/optimizer: `gemini-3.8-flash` $0.75/$3.75 through 31 Dec 2026, then $1.50/$7.50 from 1 Jan 2027;
    `gemini-3.5-flash-lite` $0.30 in (text/audio) / $2.50 out.
  - Audio is 25 tokens/s (stated for translate/transcribe models; ~1,500 tokens/min matches the $/min figures).

## 2. Tier and limits
- Docs (aistudio.google.com/docs/rate-limits), `gemini-live-1`: Free = 5 RPM, 65k TPM, **20 RPD**, 5 concurrent;
  Tier 1 = 150 RPM, 250k TPM, 5,000 RPD, 100 concurrent (tier mapping of 100/250/1000 is inferred from the page order).
- Test: 8 simultaneous sessions opened fine, but the **~21st `gemini-live-1` session of the day failed** with
  `1011 You exceeded your current quota, please check your plan and billing details`. That matches the free-tier 20/day cap.
  `gemini-4-live` and `gemini-3.8-live` kept working (separate quotas).
- **Conclusion: this key behaves like the free tier (no billing attached).** The API does not report the tier; confirm in
  the AI Studio rate-limit dashboard. `gemini-live-1` is unusable until the daily reset (midnight Pacific = 08:00 UTC = 13:30 IST).
- Side effect: I used up today's `gemini-live-1` quota with this test.

## 3. Hinglish
- Spoken Hinglish works with the starter prompt. I can't judge audio naturalness by ear: **listen to** `spikes/out/ria_gemini-4-live.wav`.
- Input transcription (caller): always Devanagari (6 of 6 samples), no setting found to change it.
- Output transcription (Ria): Roman in 4 of 6 calls (including with the default prompt), Devanagari in 2 (the 5-turn call, twice).
  `language_code=en-IN` and a "write Hindi in Roman letters" prompt line did not change the result measurably (n=1 each).
  => Roman script is not guaranteed from the API. Needs a post-processing decision (see report).
- Baseline failure already visible: with no data in the prompt Ria invents prices ("lagbhag 5 lakh ke andar") and turns run 9-11 s.

## 4. usageMetadata (gemini-4-live, 5-turn call)
- Fields: prompt_token_count, prompt_tokens_details[modality], response_token_count, response_tokens_details, thoughts_token_count, total_token_count. No cached_content_token_count appeared.
- **One report per model turn**, sent at generation_complete/turn_complete. Not one per audio chunk.
- Per-turn, not cumulative: `response_token_count` is that turn only (253, 282, 289, 223, 175).
  `prompt_token_count` is the full context re-read every turn (2322, 3310, 6808, 5310, 6126), and the AUDIO part grows every turn
  (58, 447, 824, 1242, 1566) because the caller's audio, silence included, stays in context. => **Cost = sum of all reports.**
- total_token_count == prompt + response + thoughts exactly.
- **Unresolved:** `prompt_tokens_details` sums to only 667-2439 while `prompt_token_count` is 2322-6808, and response details (253) are
  smaller than `response_token_count` (647). The unlabeled remainder is large and not explained. In the minimal 1-turn probe
  `gemini-4-live` billed 2075 prompt tokens for a 41-token text prompt; `gemini-3.8-live` 1097 vs 528; `gemini-live-1` 61 vs 61 (no gap).
  How to price the remainder must be settled, preferably on `gemini-live-1` once its quota resets.

## 5. Barge-in (gemini-4-live)
- `server_content.interrupted` arrived ~0.34 s after the caller started talking over Ria; the interrupted turn ends with `turn_complete`
  (no `generation_complete`). Audio stops; the output transcript is cut ("...private photoshoot bhi hai Louvre").
- Ria then answers the new question normally.
- Audio is delivered a little faster than real time at the start of a turn (~1.4x for the first seconds, then ~1x), so at interrupt time
  the client had received ~1 s more audio than was "played". The server cannot know what was actually played.
- When asked to repeat what she was saying, Ria re-derived a longer answer from her prompt: history holds only the truncated stub.

## 6. Other
- Output audio: `audio/pcm;rate=24000` (needs resampling to 16 kHz for INTERFACE.md).
- Inactivity: with no client input the server closed at 120.8 s with `1008 Session closed due to client inactivity`.
- `session.receive()` ends after every `turn_complete`: it must be called in a loop or the socket is not read and the session dies
  with a keepalive timeout (my first spike bug).
- GoAway: not observed; no call ran long enough. Docs say ~57 min for the connection and 15 min for audio sessions without compression.
  Untested here.
- Session resumption handles are sent at the start of the session by default.
