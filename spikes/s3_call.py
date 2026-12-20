"""Spikes 3/4/6: 5-turn Hinglish call with real streamed audio. Logs every message raw."""
import sys, re; sys.path.insert(0, os.path.dirname(__file__)) if False else None
sys.path.insert(0, "spikes")
from common import *
MODEL = sys.argv[1] if len(sys.argv) > 1 else "gemini-4-live"
VOICE = sys.argv[2] if len(sys.argv) > 2 else "Kore"
starter = open("starter_prompt.md").read().strip()
lead = json.load(open("data/lead.json"))["lead"]
SYS = starter + "\n\nCustomer details:\n" + json.dumps(lead, indent=1, ensure_ascii=False)
TURNS = [
 "Hello? Haan, kaun bol rahi hai?",
 "Haan haan, maine abhi website pe trip banaya tha. Hum do log hain, Paris aur Switzerland jaana hai.",
 "Budget paanch lakh tak hai bas. Kitna padega, ye batao pehle.",
 "Achha, aur flight kaun si hai? Wo Kuwait wali mujhe thodi lambi lag rahi hai.",
 "Theek hai, mujhe thoda sochna padega. Aap WhatsApp pe details bhej do.",
]
CHUNK = 640  # 20 ms @16k
events, usage_log, ria_audio, mimes = [], [], bytearray(), set()
T0 = time.time()
def now(): return round(time.time() - T0, 3)
turn_done = asyncio.Event()

async def receiver(s):
  try:
   while True:
    async for m in s.receive():
        sc = m.server_content
        if m.usage_metadata:
            u = m.usage_metadata.model_dump(mode="json", exclude_none=True)
            usage_log.append({"t": now(), "usage": u})
        if m.go_away: events.append({"t": now(), "kind": "go_away", "v": m.go_away.model_dump(mode="json")})
        if getattr(m, "session_resumption_update", None): events.append({"t": now(), "kind": "resumption", "v": m.session_resumption_update.model_dump(mode="json", exclude_none=True)})
        if sc:
            if sc.model_turn:
                for p in sc.model_turn.parts:
                    if p.inline_data:
                        ria_audio.extend(p.inline_data.data); mimes.add(p.inline_data.mime_type)
                        events.append({"t": now(), "kind": "audio", "bytes": len(p.inline_data.data)})
                    if p.text: events.append({"t": now(), "kind": "model_text", "v": p.text})
            if sc.input_transcription and sc.input_transcription.text: events.append({"t": now(), "kind": "in_tx", "v": sc.input_transcription.text})
            if sc.output_transcription and sc.output_transcription.text: events.append({"t": now(), "kind": "out_tx", "v": sc.output_transcription.text})
            if sc.interrupted: events.append({"t": now(), "kind": "interrupted"})
            if sc.generation_complete: events.append({"t": now(), "kind": "generation_complete"})
            if sc.turn_complete: events.append({"t": now(), "kind": "turn_complete"}); turn_done.set()
  except BaseException as e:
    events.append({"t": now(), "kind": "RX_EXC", "v": f"{type(e).__name__}: {str(e)[:300]}"}); turn_done.set()

async def stream(s, pcm):
    for i in range(0, len(pcm), CHUNK):
        await s.send_realtime_input(audio=types.Blob(data=pcm[i:i+CHUNK], mime_type="audio/pcm;rate=16000"))
        await asyncio.sleep(0.02)
async def silence(s, secs):
    z = b"\x00" * CHUNK
    for _ in range(int(secs / 0.02)):
        await s.send_realtime_input(audio=types.Blob(data=z, mime_type="audio/pcm;rate=16000")); await asyncio.sleep(0.02)

async def main():
    cfg = types.LiveConnectConfig(
        response_modalities=["AUDIO"], system_instruction=SYS,
        input_audio_transcription=types.AudioTranscriptionConfig(), output_audio_transcription=types.AudioTranscriptionConfig(),
        speech_config=types.SpeechConfig(voice_config=types.VoiceConfig(prebuilt_voice_config=types.PrebuiltVoiceConfig(voice_name=VOICE))))
    pcms = [tts_16k(t) for t in TURNS]
    async with CLIENT.aio.live.connect(model=MODEL, config=cfg) as s:
        rx = asyncio.create_task(receiver(s))
        for i, pcm in enumerate(pcms):
            turn_done.clear(); events.append({"t": now(), "kind": "CALLER_TURN", "i": i, "text": TURNS[i]})
            await stream(s, pcm)
            try:
                for _ in range(1250):          # up to 25 s of silence, until Ria's turn completes
                    await silence(s, 0.02)
                    if turn_done.is_set(): break
            except Exception as e: print("send err", e); break
            await silence(s, 1.0)
        rx.cancel()
    tag = f"{MODEL}"
    write_wav(f"spikes/out/ria_{tag}.wav", bytes(ria_audio), 24000)
    json.dump({"model": MODEL, "events": events, "usage": usage_log, "mimes": sorted(mimes)}, open(f"spikes/out/call_{tag}.json", "w"), indent=1, ensure_ascii=False)
    print("done", MODEL, "usage msgs:", len(usage_log), "ria audio s:", len(ria_audio)/2/24000, "mimes:", mimes)
import os
asyncio.run(main())
