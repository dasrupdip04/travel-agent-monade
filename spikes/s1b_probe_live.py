"""Spike 1b: does each candidate Live model ID connect on our key? Reports exact errors."""
import os, asyncio, json
from dotenv import load_dotenv
load_dotenv()
from google import genai
from google.genai import types
c = genai.Client(api_key=os.environ["GEMINI_API_KEY"], http_options=types.HttpOptions(api_version="v1beta"))
CANDS = ["gemini-live-1", "gemini-4-live", "gemini-3.8-live", "gemini-3.1-flash-live-preview",
         "gemini-2.5-flash-native-audio-preview-12-2025"]
async def probe(mid):
    out = {"model": mid}
    try:
        m = await c.aio.models.get(model=mid)
        out["models.get"] = {"name": m.name, "actions": list(m.supported_actions or [])}
    except Exception as e:
        out["models.get"] = f"ERR {type(e).__name__}: {str(e)[:160]}"
    try:
        cfg = types.LiveConnectConfig(response_modalities=["AUDIO"])
        async with c.aio.live.connect(model=mid, config=cfg) as s:
            await s.send_client_content(turns=types.Content(role="user", parts=[types.Part(text="Say hi in one word.")]), turn_complete=True)
            got_audio = 0; usage = None
            async for msg in s.receive():
                if msg.server_content and msg.server_content.model_turn:
                    for p in msg.server_content.model_turn.parts:
                        if p.inline_data: got_audio += len(p.inline_data.data)
                if msg.usage_metadata: usage = msg.usage_metadata.model_dump(mode="json", exclude_none=True)
                if msg.server_content and msg.server_content.turn_complete: break
            out["live"] = f"OK audio_bytes={got_audio}"; out["usage"] = usage
    except Exception as e:
        out["live"] = f"ERR {type(e).__name__}: {str(e)[:300]}"
    return out
async def main():
    for mid in CANDS:
        r = await probe(mid); print(json.dumps(r, indent=1)[:1200]); print("-----")
        await asyncio.sleep(2)
asyncio.run(main())
