import os, asyncio
from dotenv import load_dotenv; load_dotenv()
from google import genai
from google.genai import types
c = genai.Client(api_key=os.environ["GEMINI_API_KEY"], http_options=types.HttpOptions(api_version="v1beta"))
async def t(mid):
    try:
        async with c.aio.live.connect(model=mid, config=types.LiveConnectConfig(response_modalities=["AUDIO"])) as s:
            await s.send_client_content(turns=types.Content(role="user", parts=[types.Part(text="Say ok.")]), turn_complete=True)
            async for m in s.receive():
                if m.server_content and m.server_content.turn_complete: break
        print(mid, "OK")
    except Exception as e:
        print(mid, "ERR", str(e)[:700])
async def main():
    for m in ["gemini-live-1","gemini-4-live","gemini-3.8-live"]:
        await t(m); await asyncio.sleep(1)
asyncio.run(main())
