"""Kill the connection mid-call (abrupt TCP drop; and Gemini dying): audio.wav and call.json must still be written."""
import os, tempfile; os.environ["QUOTA_LEDGER"] = os.path.join(tempfile.gettempdir(), "q_test.jsonl")
import sys, os, json, asyncio, tempfile, unittest, wave; sys.path.insert(0, ".")
import websockets
from websockets.asyncio.server import serve
from agent.server import make_handler
from agent.versions import load_version

class Sess:
    def __init__(self, die): self.die = die
    async def receive(self):
        if self.die: await asyncio.sleep(0.3); raise RuntimeError("1011 internal error (fake)")
        while True: await asyncio.sleep(0.2); 
        yield
    async def send_realtime_input(self, **kw): pass
    async def send_tool_response(self, **kw): pass
class CM:
    def __init__(self, s): self.s = s
    async def __aenter__(self): return self.s
    async def __aexit__(self, *a): return False
def client(die):
    class Live:
        def connect(self, model, config): return CM(Sess(die))
    class Aio: live = Live()
    class C: aio = Aio()
    return C()

async def run_case(die, drop):
    d = tempfile.mkdtemp(); cfg = load_version("baseline"); cfg["model_chain"] = ["m-a"]
    async with serve(make_handler(cfg, client(die), d, asyncio.Semaphore(2)), "127.0.0.1", 0) as srv:
        port = srv.sockets[0].getsockname()[1]
        ws = await websockets.connect(f"ws://127.0.0.1:{port}/call")
        await ws.send(json.dumps({"type": "start", "call_id": "kill1", "lead": {}}))
        for _ in range(40): await ws.send(b"\x01\x02" * 320); await asyncio.sleep(0.02)
        if drop: ws.transport.abort()                      # no close frame, no hangup: the line just dies
        else: await asyncio.sleep(1.2)
        p = os.path.join(d, "kill1")
        for _ in range(60):
            if os.path.exists(os.path.join(p, "call.json")): break
            await asyncio.sleep(0.1)
        return p

class T(unittest.IsolatedAsyncioTestCase):
    async def check(self, p):
        self.assertTrue(os.path.exists(os.path.join(p, "call.json")), "call.json missing")
        c = json.load(open(os.path.join(p, "call.json"), encoding="utf-8")); self.assertEqual(c["call_id"], "kill1")
        w = wave.open(os.path.join(p, "audio.wav")); self.assertEqual((w.getnchannels(), w.getframerate()), (2, 16000)); self.assertGreater(w.getnframes(), 8000)
    async def test_tcp_abort(self): await self.check(await run_case(False, True))
    async def test_gemini_dies(self): await self.check(await run_case(True, False))
unittest.main()
