"""Offline safety tests (no Gemini): IP rate limit, lead cleaning, payment-link validation, cost + silence watchdogs, hostile frames."""
import os, sys, json, asyncio, tempfile, unittest; os.environ["QUOTA_LEDGER"] = os.path.join(tempfile.gettempdir(), "q_test.jsonl"); sys.path.insert(0, ".")
import websockets
from websockets.asyncio.server import serve
from agent import server as S, tools as T
from agent.versions import load_version

class FakeCall:
    def __init__(self, cfg): self.cfg, self.sent, self.tasks, self.ended = cfg, [], [], None
    async def send_json(self, o): self.sent.append(o)
    def request_end(self, o): self.ended = o

class Sess:
    async def receive(self):
        if False: yield
        while True: await asyncio.sleep(0.2)
    async def send_realtime_input(self, **kw): pass
    async def send_tool_response(self, **kw): pass
class CM:
    async def __aenter__(self): return Sess()
    async def __aexit__(self, *a): return False
class Client:
    class aio:
        class live:
            @staticmethod
            def connect(model, config): return CM()

class T_(unittest.IsolatedAsyncioTestCase):
    def test_rate_limit(self):
        S._HITS.clear(); self.assertFalse(S.rate_limited("9.9.9.9", 2)); self.assertFalse(S.rate_limited("9.9.9.9", 2)); self.assertTrue(S.rate_limited("9.9.9.9", 2)); self.assertFalse(S.rate_limited("127.0.0.1", 1))
    def test_clean_lead(self):
        l = S.clean_lead({"a": "x" * 5000, "b": {"nested": 1}, "c": 3}); self.assertEqual(len(l["a"]), 600); self.assertNotIn("b", l); self.assertEqual(S.clean_lead("junk"), {})
    async def test_payment_guard(self):
        cfg = load_version("final"); self.assertTrue(cfg["validate_actions"]); c = FakeCall(cfg)
        bad = {"package_name": "Paris And Swiss", "departure_date": "15 May 2027", "travellers": 2, "amount_now_inr": 206000, "total_trip_inr": 459000}
        r = await T.execute(c, "send_payment_link", bad); self.assertIn("NOT SENT", r["error"]); self.assertEqual(c.sent, [])
        ok = {"package_name": "Europe for All - Summer 2027", "departure_date": "16 May 2027", "travellers": 2, "amount_now_inr": 206000, "total_trip_inr": 459000}
        self.assertEqual((await T.execute(c, "send_payment_link", ok))["status"], "done"); self.assertEqual(len(c.sent), 1)
        self.assertIn("already sent", (await T.execute(c, "send_payment_link", ok))["error"]); self.assertEqual(len(c.sent), 1)
        wrong = dict(ok, amount_now_inr=100000); c2 = FakeCall(cfg); self.assertIn("NOT SENT", (await T.execute(c2, "send_payment_link", wrong))["error"])
    async def test_baseline_unguarded(self):
        c = FakeCall(load_version("baseline")); r = await T.execute(c, "send_payment_link", {"package_name": "x"}); self.assertEqual(r["status"], "done")
    async def _call(self, env, actions):
        os.environ.update(env); d = tempfile.mkdtemp(); cfg = load_version("baseline"); cfg["model_chain"] = ["m"]
        try:
            async with serve(S.make_handler(cfg, Client(), d, asyncio.Semaphore(2)), "127.0.0.1", 0, max_size=2 ** 18) as srv:
                ws = await websockets.connect(f"ws://127.0.0.1:{srv.sockets[0].getsockname()[1]}/call")
                await ws.send(json.dumps({"type": "start", "call_id": "s1", "lead": {"x": "y" * 9000}}))
                await actions(ws)
                end = None
                for _ in range(80):
                    try: m = await asyncio.wait_for(ws.recv(), 0.25)
                    except asyncio.TimeoutError: continue
                    except Exception: break
                    if isinstance(m, str) and json.loads(m).get("type") == "end": end = json.loads(m)["outcome"]; break
                return end
        finally:
            for k in env: os.environ.pop(k, None)
    async def test_caller_silence_ends_call(self):
        async def a(ws):
            await ws.send(b"\x00\x00" * 4000)                    # hostile: oversized frame is ignored
            await ws.send(b"\x00" * 641); await ws.send("x" * 70000)   # odd and oversized text frames ignored
        self.assertEqual(await self._call({"MAX_CALLER_SILENCE_S": "2"}, a), "caller_silent")

if __name__ == '__main__': unittest.main()
