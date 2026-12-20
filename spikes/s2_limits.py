"""Spike 2: empirically detect tier. N concurrent live-1 sessions, then sequential burst. Tiny prompts."""
import os, asyncio, time, sys
from dotenv import load_dotenv; load_dotenv()
from google import genai
from google.genai import types
c = genai.Client(api_key=os.environ["GEMINI_API_KEY"], http_options=types.HttpOptions(api_version="v1beta"))
MODEL = "gemini-live-1"
async def one(i, hold=4.0):
    t0 = time.time()
    try:
        async with c.aio.live.connect(model=MODEL, config=types.LiveConnectConfig(response_modalities=["AUDIO"])) as s:
            await s.send_client_content(turns=types.Content(role="user", parts=[types.Part(text="Say ok.")]), turn_complete=True)
            async for m in s.receive():
                if m.server_content and m.server_content.turn_complete: break
            await asyncio.sleep(hold)
        return (i, "OK", round(time.time()-t0, 1))
    except Exception as e:
        return (i, f"ERR {type(e).__name__}: {str(e)[:140]}", round(time.time()-t0, 1))
async def main():
    n = int(sys.argv[1]); mode = sys.argv[2]
    if mode == "concurrent":
        res = await asyncio.gather(*[one(i) for i in range(n)])
    else:
        res = []
        for i in range(n):
            res.append(await one(i, hold=0.2))
    ok = sum(1 for r in res if r[1] == "OK")
    for r in res: print(r)
    print(f"{mode}: {ok}/{n} ok")
asyncio.run(main())
