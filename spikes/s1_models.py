"""Spike 1: list models on our key; show Live-capable ones. Never prints the key."""
import os, json
from dotenv import load_dotenv
load_dotenv()
from google import genai
c = genai.Client(api_key=os.environ["GEMINI_API_KEY"])
rows = []
for m in c.models.list():
    acts = list(m.supported_actions or [])
    rows.append((m.name, acts, m.display_name, getattr(m, "description", "") or ""))
print("total models:", len(rows))
for n, a, d, _ in sorted(rows):
    if any(k in n.lower() for k in ("live", "audio", "native", "tts", "transcribe", "flash", "pro", "helium")):
        print(f"{n:55s} {','.join(a)[:60]:60s} | {d}")
json.dump([dict(name=n, actions=a, display=d) for n, a, d, _ in rows], open("spikes/out_models.json", "w"), indent=1)
