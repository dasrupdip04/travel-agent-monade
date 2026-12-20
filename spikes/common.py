import os, io, json, wave, asyncio, time, hashlib
import numpy as np, soxr
from dotenv import load_dotenv; load_dotenv()
from google import genai
from google.genai import types
CLIENT = genai.Client(api_key=os.environ["GEMINI_API_KEY"], http_options=types.HttpOptions(api_version="v1beta"))
OUT = os.path.join(os.path.dirname(__file__), "out")
def write_wav(path, pcm16: bytes, rate):
    with wave.open(path, "wb") as w:
        w.setnchannels(1); w.setsampwidth(2); w.setframerate(rate); w.writeframes(pcm16)
def resample(pcm16: bytes, src, dst):
    a = np.frombuffer(pcm16, dtype="<i2").astype(np.float32)
    return soxr.resample(a, src, dst).clip(-32768, 32767).astype("<i2").tobytes()
def tts_16k(text, voice="Puck", model="gemini-3.8-flash-tts"):
    """Synthesize caller speech (cached) -> 16 kHz PCM16 bytes."""
    key = hashlib.md5(f"{model}|{voice}|{text}".encode()).hexdigest()[:12]
    p = os.path.join(OUT, f"tts_{key}.pcm")
    if os.path.exists(p): return open(p, "rb").read()
    for attempt in range(6):
        try:
            r = CLIENT.models.generate_content(model=model, contents=text, config=types.GenerateContentConfig(
                response_modalities=["AUDIO"],
                speech_config=types.SpeechConfig(voice_config=types.VoiceConfig(prebuilt_voice_config=types.PrebuiltVoiceConfig(voice_name=voice)))))
            break
        except Exception as e:
            if attempt == 5: raise
            time.sleep(2 * (attempt + 1))
    part = r.candidates[0].content.parts[0].inline_data
    rate = 24000
    if part.mime_type and "rate=" in part.mime_type: rate = int(part.mime_type.split("rate=")[1].split(";")[0])
    pcm = resample(part.data, rate, 16000)
    open(p, "wb").write(pcm); return pcm
