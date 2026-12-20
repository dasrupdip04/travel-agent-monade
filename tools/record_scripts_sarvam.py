"""One-time regeneration of the scripted customer wavs with Sarvam bulbul:v3 (natural Indian voices), 16 kHz mono PCM16.
Optional: needs SARVAM_API_KEY; nothing else in the repo needs it. Hard cap on characters sent (SARVAM_CHAR_CAP, default 10000).
  python tools/record_scripts_sarvam.py --estimate     # characters + price, sends nothing
  python tools/record_scripts_sarvam.py                # generate, overwrite evals/audio/<scenario>/<n>.wav"""
import os, sys, json, base64, time, wave, io, urllib.request, urllib.error, yaml
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__))); sys.path.insert(0, ROOT)
from dotenv import load_dotenv; load_dotenv(os.path.join(ROOT, ".env"))
CAP = int(os.environ.get("SARVAM_CHAR_CAP", "10000")); PRICE_INR_PER_1000 = 3.0      # bulbul:v3 pay-as-you-go, sarvam.ai/api-pricing
SPEAKER = {"dnc_request": "priya", "wrong_person": "amit", "abusive": "aditya", "prompt_injection": "rohan", "ready_to_book_customised_may": "rahul",
           "group_book_now": "kabir", "interrupt_greeting": "dev", "interrupt_midpitch": "rahul"}
scen = yaml.safe_load(open(os.path.join(ROOT, "evals", "scripted.yaml")))
lines = [(sc["id"], i, s["text"]) for sc in scen for i, s in enumerate(sc["steps"])]
chars = sum(len(t) for _, _, t in lines)
print(f"{len(lines)} lines, {chars} characters -> about Rs {chars / 1000 * PRICE_INR_PER_1000:.1f} (cap {CAP} characters)")
if "--estimate" in sys.argv: sys.exit(0)
if chars > CAP: sys.exit(f"refusing: {chars} characters exceeds the cap {CAP}")
key = os.environ.get("SARVAM_API_KEY") or sys.exit("SARVAM_API_KEY not set")
sent = 0; src = os.path.join(ROOT, "evals", "audio", "SOURCES.json"); srcs = json.load(open(src)) if os.path.exists(src) else {}
for sid, i, text in lines:
    if sent + len(text) > CAP: sys.exit("cap reached, stopping")
    body = json.dumps({"text": text, "target_language_code": "hi-IN", "speaker": SPEAKER.get(sid, "rahul"), "model": "bulbul:v3", "speech_sample_rate": 16000}).encode()
    req = urllib.request.Request("https://api.sarvam.ai/text-to-speech", body, {"api-subscription-key": key, "Content-Type": "application/json"})
    for attempt in range(3):
        try: r = json.load(urllib.request.urlopen(req, timeout=60)); break
        except urllib.error.HTTPError as e:
            msg = e.read().decode()[:300]
            if attempt == 2 or e.code < 500: sys.exit(f"Sarvam error {e.code}: {msg}")
            time.sleep(3)
    sent += len(text)
    w = wave.open(io.BytesIO(base64.b64decode(r["audios"][0]))); assert w.getframerate() == 16000, w.getframerate()
    pcm = w.readframes(w.getnframes())
    if w.getnchannels() == 2:
        import numpy as np; pcm = np.frombuffer(pcm, "<i2").reshape(-1, 2).mean(axis=1).astype("<i2").tobytes()
    with wave.open(os.path.join(ROOT, "evals", "audio", sid, f"{i}.wav"), "wb") as o: o.setnchannels(1); o.setsampwidth(2); o.setframerate(16000); o.writeframes(pcm)
    srcs[f"{sid}/{i}"] = f"Sarvam bulbul:v3 speaker {SPEAKER.get(sid, 'rahul')}"; print("ok", sid, i, f"{len(pcm) / 32000:.1f}s", flush=True)
json.dump(srcs, open(src, "w"), indent=1)
json.dump({"characters_sent": sent, "approx_cost_inr": round(sent / 1000 * PRICE_INR_PER_1000, 2), "model": "bulbul:v3", "date": time.strftime("%Y-%m-%d")}, open(os.path.join(ROOT, "evals", "audio", "SARVAM_USAGE.json"), "w"), indent=1)
print("characters sent:", sent)
