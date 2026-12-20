"""Spike 5: barge-in. Ask for a long answer, interrupt mid-speech, then probe what the model remembers."""
import sys; sys.path.insert(0, "spikes")
from common import *
MODEL = sys.argv[1]
starter = open("starter_prompt.md").read().strip()
lead = json.load(open("data/lead.json"))["lead"]
SYS = starter + "\n\nCustomer details:\n" + json.dumps(lead, indent=1, ensure_ascii=False)
CHUNK = 640
ev, usage, audio_log = [], [], []   # audio_log: (t, nbytes)
T0 = time.time(); now = lambda: round(time.time() - T0, 3)
async def rx(s):
  try:
    while True:
      async for m in s.receive():
        sc = m.server_content
        if m.usage_metadata: usage.append({"t": now(), "u": m.usage_metadata.model_dump(mode="json", exclude_none=True)})
        if m.go_away: ev.append({"t": now(), "k": "go_away", "v": m.go_away.model_dump(mode="json")})
        if sc:
            if sc.model_turn:
                for p in sc.model_turn.parts:
                    if p.inline_data: audio_log.append((now(), len(p.inline_data.data)))
            if sc.input_transcription and sc.input_transcription.text: ev.append({"t": now(), "k": "in_tx", "v": sc.input_transcription.text})
            if sc.output_transcription and sc.output_transcription.text: ev.append({"t": now(), "k": "out_tx", "v": sc.output_transcription.text})
            if sc.interrupted: ev.append({"t": now(), "k": "INTERRUPTED"})
            if sc.generation_complete: ev.append({"t": now(), "k": "generation_complete"})
            if sc.turn_complete: ev.append({"t": now(), "k": "turn_complete"})
  except BaseException as e: ev.append({"t": now(), "k": "RX_END", "v": f"{type(e).__name__}"})
async def stream(s, pcm):
    for i in range(0, len(pcm), CHUNK):
        await s.send_realtime_input(audio=types.Blob(data=pcm[i:i+CHUNK], mime_type="audio/pcm;rate=16000")); await asyncio.sleep(0.02)
async def sil(s, secs):
    for _ in range(int(secs/0.02)):
        await s.send_realtime_input(audio=types.Blob(data=b"\0"*CHUNK, mime_type="audio/pcm;rate=16000")); await asyncio.sleep(0.02)
async def main():
    cfg = types.LiveConnectConfig(response_modalities=["AUDIO"], system_instruction=SYS,
        input_audio_transcription=types.AudioTranscriptionConfig(), output_audio_transcription=types.AudioTranscriptionConfig(),
        speech_config=types.SpeechConfig(voice_config=types.VoiceConfig(prebuilt_voice_config=types.PrebuiltVoiceConfig(voice_name="Kore"))))
    a = tts_16k("Haan boliye. Mujhe Paris ka poora din ka itinerary detail mein samjhao, ek ek cheez.")
    b = tts_16k("Ruko ruko, ek minute. Pehle ye batao ki hotel kaunsa hai?")
    c = tts_16k("Achha, aap abhi kya bol rahi thi, wo pura repeat karo?")
    async with CLIENT.aio.live.connect(model=MODEL, config=cfg) as s:
        t = asyncio.create_task(rx(s))
        ev.append({"t": now(), "k": "CALLER_long_question"}); await stream(s, a)
        await sil(s, 5.0)                                   # let Ria talk ~5 s
        ev.append({"t": now(), "k": "CALLER_BARGE_IN_START"}); await stream(s, b)
        ev.append({"t": now(), "k": "CALLER_BARGE_IN_END"})
        await sil(s, 14.0)
        ev.append({"t": now(), "k": "CALLER_probe_history"}); await stream(s, c)
        await sil(s, 14.0)
        t.cancel()
    # audio timing: how fast does audio arrive relative to wall clock?
    tot = 0; rows = []
    for tt, n in audio_log: tot += n; rows.append((tt, tot / 2 / 24000))
    json.dump({"ev": ev, "usage": usage, "audio_cum": rows}, open(f"spikes/out/bargein_{MODEL}.json", "w"), indent=1, ensure_ascii=False)
    print("done")
asyncio.run(main())
