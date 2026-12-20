"""Spike 6b: connect, send NOTHING, see when/how the server closes."""
import sys; sys.path.insert(0, "spikes")
from common import *
MODEL = sys.argv[1]
async def main():
    t0 = time.time()
    cfg = types.LiveConnectConfig(response_modalities=["AUDIO"], system_instruction="You are Ria. Wait for the customer.")
    try:
        async with CLIENT.aio.live.connect(model=MODEL, config=cfg) as s:
            async for m in s.receive():
                print(round(time.time()-t0,1), "msg", str(m)[:200])
            print(round(time.time()-t0,1), "receive() ended without error")
            while True:
                async for m in s.receive(): print(round(time.time()-t0,1), "msg", str(m)[:200])
    except Exception as e:
        print(round(time.time()-t0,1), "CLOSED:", type(e).__name__, str(e)[:300])
asyncio.run(main())
