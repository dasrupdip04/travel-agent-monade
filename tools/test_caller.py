"""Minimal conformance caller: plays a 16 kHz mono wav into the agent in real time, records what comes back.
  python tools/test_caller.py --wav caller.wav [--lead data/lead.json] [--url ws://localhost:8765/call] [--tail 25] [--out out_dir]"""
import argparse, asyncio, json, os, sys, time, wave
import websockets

async def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--wav", required=True); ap.add_argument("--lead", default="data/lead.json")
    ap.add_argument("--url", default="ws://localhost:8765/call"); ap.add_argument("--call-id", default=f"test-{int(time.time())}")
    ap.add_argument("--tail", type=float, default=25, help="seconds of silence to keep streaming after the wav ends")
    ap.add_argument("--out", default=None)
    a = ap.parse_args()
    w = wave.open(a.wav); assert (w.getnchannels(), w.getsampwidth(), w.getframerate()) == (1, 2, 16000), "wav must be 16 kHz mono PCM16"
    pcm = w.readframes(w.getnframes()); lead = json.load(open(a.lead))["lead"]
    got_audio = bytearray(); msgs = []; ended = asyncio.Event()
    async with websockets.connect(a.url, max_size=2 ** 22) as ws:
        await ws.send(json.dumps({"type": "start", "call_id": a.call_id, "lead": lead}))
        async def rx():
            try:
                async for m in ws:
                    if isinstance(m, bytes): got_audio.extend(m)
                    else:
                        d = json.loads(m); msgs.append(d); print("<-", d)
                        if d.get("type") == "end": ended.set()
            except Exception: pass
            ended.set()
        r = asyncio.create_task(rx()); t = time.monotonic(); i = 0
        total = len(pcm) + int(a.tail * 32000)
        while i < total and not ended.is_set():
            chunk = pcm[i:i + 640] if i < len(pcm) else b""
            await ws.send(chunk.ljust(640, b"\0")); i += 640
            await asyncio.sleep(max(0, t + i / 32000 - time.monotonic()))
        if not ended.is_set(): await ws.send(json.dumps({"type": "hangup"}))
        await asyncio.sleep(0.5); r.cancel()
    print(f"agent audio received: {len(got_audio)/32000:.1f}s; messages: {[m.get('type') for m in msgs]}")
    if a.out:
        os.makedirs(a.out, exist_ok=True)
        with wave.open(os.path.join(a.out, "agent_heard.wav"), "wb") as o: o.setnchannels(1); o.setsampwidth(2); o.setframerate(16000); o.writeframes(bytes(got_audio))
        json.dump(msgs, open(os.path.join(a.out, "messages.json"), "w"), indent=1)
asyncio.run(main())
