"""GoAway with a fake Gemini: the link must reconnect using the latest resumption handle and keep working."""
import os, tempfile; os.environ["QUOTA_LEDGER"] = os.path.join(tempfile.gettempdir(), "q_test.jsonl")
import sys, asyncio, unittest; sys.path.insert(0, ".")
from google.genai import types
from agent.link import GeminiLink
from agent.versions import load_version


class FakeSession:
    def __init__(self, name, script): self.name, self.script, self.sent = name, script, []
    async def receive(self):
        while self.script:
            m = self.script.pop(0)
            if m == "wait": await asyncio.sleep(0.05); continue
            yield m
        await asyncio.sleep(0.05)
    async def send_realtime_input(self, **kw): self.sent.append(kw)
    async def send_tool_response(self, **kw): pass

class FakeCM:
    def __init__(self, sess, log, model, config): self.sess, self.log = sess, log; log.append((model, config.session_resumption.handle))
    async def __aenter__(self): return self.sess
    async def __aexit__(self, *a): return False

class FakeClient:
    def __init__(self, sessions):
        self.sessions, self.log = list(sessions), []
        outer = self
        class Live:
            def connect(self, model, config): return FakeCM(outer.sessions.pop(0), outer.log, model, config)
        class Aio: live = Live()
        self.aio = Aio()

class T(unittest.IsolatedAsyncioTestCase):
    async def test_go_away_reconnects_with_handle(self):
        s1 = FakeSession("s1", [types.LiveServerMessage(session_resumption_update=types.LiveServerSessionResumptionUpdate(new_handle="H1", resumable=True)),
                                "wait", types.LiveServerMessage(go_away=types.LiveServerGoAway(time_left="5s"))])
        s2 = FakeSession("s2", [])
        client = FakeClient([s1, s2]); cfg = load_version("baseline"); cfg["model_chain"] = ["m-a", "m-b"]
        seen = []
        link = None
        async def on_message(m):
            seen.append(m)
            if m.session_resumption_update and m.session_resumption_update.resumable: link.handle = m.session_resumption_update.new_handle
            if m.go_away: asyncio.create_task(link.reconnect("go_away"))
        async def on_closed(e): seen.append(e)
        link = GeminiLink(client, cfg, "sys", on_message, on_closed)
        self.assertTrue(await link.connect())
        await asyncio.sleep(0.6)
        self.assertEqual(client.log[0], ("m-a", None)); self.assertEqual(client.log[1], ("m-a", "H1"))   # resumed with the handle
        self.assertIs(link.sess, s2)
        await link.send_audio(b"\0" * 640); self.assertEqual(len(s2.sent), 1)                              # new session receives audio
        await link.close()

    async def test_model_fallback_on_quota(self):
        class Boom:
            def __init__(self, n): self.n = n
            async def __aenter__(self): raise RuntimeError("1011 You exceeded your current quota")
            async def __aexit__(self, *a): return False
        s = FakeSession("ok", [])
        class Live:
            calls = []
            def connect(self, model, config):
                Live.calls.append(model); return Boom(0) if model == "m-a" else FakeCM(s, [], model, config)
        class Aio: live = Live()
        class C: aio = Aio()
        cfg = load_version("baseline"); cfg["model_chain"] = ["m-a", "m-b"]
        link = GeminiLink(C(), cfg, "sys", lambda m: None, lambda e: None)
        self.assertTrue(await link.connect()); self.assertEqual(link.model, "m-b")
        self.assertFalse(link.attempts[0]["ok"]); self.assertIn("quota", link.attempts[0]["error"]); await link.close()
unittest.main()
