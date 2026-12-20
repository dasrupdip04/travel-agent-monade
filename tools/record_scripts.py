"""Record the scripted customers' lines once with the TTS model (gemini-3.8-flash-tts) -> evals/audio/<scenario>/<n>.wav. Skips wavs that exist.
  python tools/record_scripts.py [scenario_id ...]"""
import os, sys, yaml, time, wave
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__))); sys.path.insert(0, ROOT)
from dotenv import load_dotenv; load_dotenv(os.path.join(ROOT, ".env"))
from google import genai
from google.genai import types
from agent import quota
import numpy as np, soxr, subprocess, tempfile, json
LOCAL = os.environ.get("LOCAL_TTS", "") == "1"      # LOCAL_TTS=1: use macOS `say` (no quota). Auto-selected when the TTS model's free daily limit (10/day) is hit.
def local_say(text, voice, out):
    t = tempfile.mktemp(suffix=".aiff"); subprocess.run(["say", "-v", voice, "-o", t, text], check=True)
    subprocess.run(["afconvert", "-f", "WAVE", "-d", "LEI16@16000", "-c", "1", t, out], check=True); os.remove(t)
TTS = os.environ.get("TTS_MODEL", "gemini-3.8-flash-tts")
client = genai.Client(api_key=os.environ["GEMINI_API_KEY"], http_options=types.HttpOptions(api_version="v1beta"))
only = set(sys.argv[1:]); n_req = 0
r = None
for sc in yaml.safe_load(open(os.path.join(ROOT, "evals", "scripted.yaml"))):
    if only and sc["id"] not in only: continue
    os.makedirs(os.path.join(ROOT, "evals", "audio", sc["id"]), exist_ok=True)
    for i, s in enumerate(sc["steps"]):
        p = os.path.join(ROOT, "evals", "audio", sc["id"], f"{i}.wav")
        if os.path.exists(p): continue
        src = os.path.join(ROOT, "evals", "audio", "SOURCES.json"); srcs = json.load(open(src)) if os.path.exists(src) else {}
        if LOCAL:
            local_say(s["text"], "Tara" if sc.get("voice") == "Aoede" else "Rishi", p); srcs[f"{sc['id']}/{i}"] = "macOS say (local fallback)"; json.dump(srcs, open(src, "w"), indent=1); print("local", sc["id"], i); continue
        for attempt in range(6):
            try:
                r = client.models.generate_content(model=TTS, contents="Say this naturally, like a real person on a phone call in Mumbai: " + s["text"], config=types.GenerateContentConfig(
                    response_modalities=["AUDIO"], speech_config=types.SpeechConfig(voice_config=types.VoiceConfig(prebuilt_voice_config=types.PrebuiltVoiceConfig(voice_name=sc.get("voice", "Puck"))))))
                quota.log(TTS, "request", "tts", True); n_req += 1; break
            except Exception as e:
                quota.log(TTS, "request", "tts", False, str(e))
                if "RESOURCE_EXHAUSTED" in str(e) or "429" in str(e):
                    print("TTS free daily limit reached -> switching to local macOS voices for the rest"); LOCAL = True; r = None; break
                if attempt == 5 or not any(k in str(e) for k in ("503", "500", "UNAVAILABLE")): raise
                time.sleep(3 * (attempt + 1))
        if r is None:
            local_say(s["text"], "Tara" if sc.get("voice") == "Aoede" else "Rishi", p); srcs[f"{sc['id']}/{i}"] = "macOS say (local fallback)"; json.dump(srcs, open(src, "w"), indent=1); print("local", sc["id"], i); continue
        srcs[f"{sc['id']}/{i}"] = f"{TTS}"; json.dump(srcs, open(src, "w"), indent=1)
        part = r.candidates[0].content.parts[0].inline_data; rate = 24000
        if part.mime_type and "rate=" in part.mime_type: rate = int(part.mime_type.split("rate=")[1].split(";")[0])
        a = soxr.resample(np.frombuffer(part.data, dtype="<i2").astype(np.float32), rate, 16000).clip(-32768, 32767).astype("<i2")
        with wave.open(p, "wb") as w: w.setnchannels(1); w.setsampwidth(2); w.setframerate(16000); w.writeframes(a.tobytes())
        print("recorded", sc["id"], i, f"{len(a)/16000:.1f}s", flush=True)
print("TTS requests used:", n_req)
