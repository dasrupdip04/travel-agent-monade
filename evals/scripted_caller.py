"""Scripted customer: replays pre-recorded wav lines at defined moments over the same WebSocket protocol. No Live session on the customer side
(one Live session per call instead of two), fully repeatable. Step modes:
  after_agent  (default) wait until Ria finished speaking (gap_s of silence), then speak after delay_s
  interrupt    start talking `after_agent_s` seconds into Ria's current turn (barge-in test)
  at           start at a fixed time `at_s` after the call began
Each injection time is logged, so barge-in can be checked end to end."""
import asyncio, json, os, time, wave
import websockets
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))

def load_wav(path):
    w = wave.open(path); assert (w.getnchannels(), w.getsampwidth(), w.getframerate()) == (1, 2, 16000), path
    return w.readframes(w.getnframes())

def audio_path(sc_id, i): return os.path.join(ROOT, "evals", "audio", sc_id, f"{i}.wav")

async def run_scripted_call(url, call_id, lead, sc, max_s=240, gap_s=1.0):
    t0 = time.monotonic(); now = lambda: round(time.monotonic() - t0, 2)
    info = {"agent_end": None, "hung_up": False, "agent_msgs": [], "error": None, "injections": [], "scripted": True}
    out_q = bytearray(); st = {"last_audio": None, "turn_start": None, "spoke_since_line": False}
    stop = asyncio.Event()
    steps = sc["steps"]
    try:
        async with websockets.connect(url, max_size=2 ** 22) as ws:
            await ws.send(json.dumps({"type": "start", "call_id": call_id, "lead": lead}))
            async def rx():
                try:
                    async for m in ws:
                        if isinstance(m, bytes):
                            t = time.monotonic()
                            if st["last_audio"] is None or t - st["last_audio"] > 0.6: st["turn_start"] = t
                            st["last_audio"] = t; st["spoke_since_line"] = True
                        else:
                            d = json.loads(m); info["agent_msgs"].append({"t": now(), **d})
                            if d.get("type") == "end": info["agent_end"] = d.get("outcome"); stop.set()
                except Exception: pass
                stop.set()
            async def mouth():                       # 20 ms frames, silence when the script is not talking
                nxt = time.monotonic()
                while not stop.is_set():
                    frame = bytes(out_q[:640]); del out_q[:640]
                    try: await ws.send(frame.ljust(640, b"\0"))
                    except Exception: return
                    nxt += 0.02; await asyncio.sleep(max(0, nxt - time.monotonic()))
            def agent_speaking(): return st["last_audio"] is not None and time.monotonic() - st["last_audio"] < 0.5
            async def wait_quiet():
                while not stop.is_set():
                    if st["spoke_since_line"] and st["last_audio"] and time.monotonic() - st["last_audio"] >= gap_s: return True
                    await asyncio.sleep(0.05)
            async def script():
                for i, s in enumerate(steps):
                    mode = s.get("mode", "after_agent"); t_wait = time.monotonic()
                    async def ready():
                        if mode == "at":
                            await asyncio.sleep(max(0, s["at_s"] - (time.monotonic() - t0)))
                        elif mode == "interrupt":
                            while not stop.is_set():
                                if agent_speaking() and st["turn_start"] and time.monotonic() - st["turn_start"] >= s.get("after_agent_s", 2.0): return
                                await asyncio.sleep(0.02)
                        else: await wait_quiet(); await asyncio.sleep(s.get("delay_s", 0.3))
                    try: await asyncio.wait_for(ready(), 25)
                    except asyncio.TimeoutError: info["injections"].append({"step": i, "note": "timeout waiting; played anyway"})
                    if stop.is_set(): return
                    pcm = load_wav(audio_path(sc["id"], i))
                    info["injections"].append({"step": i, "t": now(), "mode": mode, "text": s.get("text"), "agent_speaking": agent_speaking(), "dur_s": round(len(pcm) / 32000, 2)})
                    out_q.extend(pcm); st["spoke_since_line"] = False
                    while out_q and not stop.is_set(): await asyncio.sleep(0.05)
                await wait_quiet()                                         # let Ria answer the last line
                for _ in range(int(sc.get("final_wait_s", 8) / 0.1)):      # she may end the call herself
                    if stop.is_set(): return
                    await asyncio.sleep(0.1)
                info["hung_up"] = True
                try: await ws.send(json.dumps({"type": "hangup"}))
                except Exception: pass
                await asyncio.sleep(0.5); stop.set()
            tasks = [asyncio.create_task(f()) for f in (rx, mouth, script)]
            try: await asyncio.wait_for(stop.wait(), max_s)
            except asyncio.TimeoutError:
                info["error"] = f"timeout after {max_s}s"
                try: await ws.send(json.dumps({"type": "hangup"}))
                except Exception: pass
            for t in tasks: t.cancel()
    except Exception as e:
        info["error"] = f"{type(e).__name__}: {str(e)[:300]}"
    return {"call_id": call_id, "model": "scripted(tts wavs)", "duration_s": now(), "info": info,
            "customer_transcript": [{"who": "customer", "t": j.get("t"), "text": j.get("text")} for j in info["injections"] if j.get("text")], "usage": []}

def barge_in_report(info, max_clear_s=1.5):
    """For every interrupt injection made while Ria was speaking: did Ria's `clear` arrive within max_clear_s?"""
    clears = [m["t"] for m in info["agent_msgs"] if m.get("type") == "clear"]; rep = []
    for j in info["injections"]:
        if j.get("mode") != "interrupt" or "t" not in j: continue
        c = [x for x in clears if j["t"] <= x <= j["t"] + max_clear_s + 1.0]
        rep.append({"step": j["step"], "t": j["t"], "agent_was_speaking": j["agent_speaking"], "clear_after_s": round(c[0] - j["t"], 2) if c else None,
                    "passed": bool(j["agent_speaking"] and c and c[0] - j["t"] <= max_clear_s)})
    return rep
