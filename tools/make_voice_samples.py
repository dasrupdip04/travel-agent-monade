"""Same Hinglish line in 4 voices, spoken by the actual Live model (so it sounds like Ria will)."""
import asyncio, os, sys
sys.path.insert(0, "spikes")
from common import CLIENT, write_wav, types
MODEL = os.environ.get("SAMPLE_MODEL", "gemini-4-live")
VOICES = os.environ.get("SAMPLE_VOICES", "Kore,Aoede,Leda,Sulafat").split(",")
LINE = "Hi Rohan, main Ria bol rahi hoon Thomas Cook se. Abhi aapne website pe Paris aur Switzerland ka trip banaya tha, usi ke baare mein baat karni thi. Do-teen minute theek rahenge?"
async def one(v):
    cfg = types.LiveConnectConfig(response_modalities=["AUDIO"],
        system_instruction="You are a voice actor. Read aloud EXACTLY the text the user sends, word for word, in a warm, natural, friendly Indian woman's phone voice. Say nothing else.",
        speech_config=types.SpeechConfig(voice_config=types.VoiceConfig(prebuilt_voice_config=types.PrebuiltVoiceConfig(voice_name=v))))
    pcm = bytearray()
    async with CLIENT.aio.live.connect(model=MODEL, config=cfg) as s:
        await s.send_realtime_input(text=LINE)
        while True:
            async for m in s.receive():
                sc = m.server_content
                if sc and sc.model_turn:
                    for p in sc.model_turn.parts:
                        if p.inline_data: pcm.extend(p.inline_data.data)
                if sc and sc.turn_complete: break
            else: continue
            break
    write_wav(f"samples/ria_voice_{v}.wav", bytes(pcm), 24000); print(v, round(len(pcm) / 48000, 1), "s")
async def main():
    for v in VOICES: await one(v)
asyncio.run(main())
