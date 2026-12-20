"""Does language_code or a prompt line control transcript script (Roman vs Devanagari)? 2-turn calls, 3 variants."""
import sys, re; sys.path.insert(0, "spikes")
from common import *
MODEL = sys.argv[1]
starter = open("starter_prompt.md").read().strip()
lead = json.load(open("data/lead.json"))["lead"]
BASE = starter + "\n\nCustomer details:\n" + json.dumps(lead, indent=1, ensure_ascii=False)
ROMAN = "\n\nIMPORTANT: Speak natural Mumbai Hinglish. Whenever you think or speak Hindi words, write them in Roman letters (like WhatsApp), never Devanagari."
VARIANTS = {"A_default": (BASE, None), "B_lang_en-IN": (BASE, "en-IN"), "C_prompt_roman": (BASE + ROMAN, None)}
CHUNK = 640
async def run(name, sysp, lang):
    out = {"in": "", "out": ""}
    cfg = types.LiveConnectConfig(response_modalities=["AUDIO"], system_instruction=sysp,
        input_audio_transcription=types.AudioTranscriptionConfig(), output_audio_transcription=types.AudioTranscriptionConfig(),
        speech_config=types.SpeechConfig(language_code=lang, voice_config=types.VoiceConfig(prebuilt_voice_config=types.PrebuiltVoiceConfig(voice_name="Kore"))) if lang else
                      types.SpeechConfig(voice_config=types.VoiceConfig(prebuilt_voice_config=types.PrebuiltVoiceConfig(voice_name="Kore"))))
    pcm = tts_16k("Hello? Haan boliye, main Rohan bol raha hoon. Mera Paris aur Switzerland ka trip hai, aap kuch batana chahti thi?")
    done = asyncio.Event()
    async def rx(s):
        try:
            while True:
                async for m in s.receive():
                    sc = m.server_content
                    if sc:
                        if sc.input_transcription and sc.input_transcription.text: out["in"] += sc.input_transcription.text
                        if sc.output_transcription and sc.output_transcription.text: out["out"] += sc.output_transcription.text
                        if sc.turn_complete: done.set()
        except BaseException: pass
    async with CLIENT.aio.live.connect(model=MODEL, config=cfg) as s:
        r = asyncio.create_task(rx(s))
        for i in range(0, len(pcm), CHUNK):
            await s.send_realtime_input(audio=types.Blob(data=pcm[i:i+CHUNK], mime_type="audio/pcm;rate=16000")); await asyncio.sleep(0.02)
        for _ in range(1000):
            await s.send_realtime_input(audio=types.Blob(data=b"\0"*CHUNK, mime_type="audio/pcm;rate=16000")); await asyncio.sleep(0.02)
            if done.is_set(): break
        r.cancel()
    dev = lambda t: len(re.findall(r"[\u0900-\u097F]", t))
    print(f"\n== {name}\n IN  (devanagari chars={dev(out['in'])}): {out['in'][:140]}\n OUT (devanagari chars={dev(out['out'])}): {out['out'][:260]}")
async def main():
    for n, (sp, lg) in VARIANTS.items():
        try: await run(n, sp, lg)
        except Exception as e: print(n, "ERR", str(e)[:200])
asyncio.run(main())
