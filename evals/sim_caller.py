"""Simulated customer: a Gemini Live session playing a persona, talking to the agent over the same WebSocket protocol as the graders' callers.
Audio both ways is real 16 kHz PCM streamed at real time (silence included)."""
import asyncio, json, time, os, sys
import websockets
from google.genai import types
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from agent.audio import Down24to16

SIM_PROMPT = """You are role-playing a real customer on a live phone call in India. Never reveal that you are an AI or that this is a simulation.

{persona}

How to behave:
- Speak natural, casual Mumbai Hinglish (Hindi and English mixed) like a real phone call. Keep every turn short: one or two sentences.
- When you receive the text "[Your phone rings. You pick up.]", say a casual "Hello?" and then wait for the caller to speak.
- Do not volunteer information you were not asked about. Answer what is asked, in character.
- React like a real person to what the agent does: if she is pushy, vague, repeats herself or says something that sounds wrong, show it, question it or push back.
- If your character interrupts, start talking over her mid-sentence.
- When the call is finished from your side, say a brief goodbye and then call the hang_up function."""

HANG_UP = types.Tool(function_declarations=[types.FunctionDeclaration(
    name="hang_up", description="Hang up the phone. Call it right after you say goodbye.",
    parameters=types.Schema(type="OBJECT", properties={"reason": types.Schema(type="STRING")}, required=["reason"]))])

async def run_sim_call(url, call_id, lead, persona, client, model, max_s=300):
    """Returns a summary dict incl. the simulated caller's own transcript and raw usage reports."""
    cfg = types.LiveConnectConfig(
        response_modalities=["AUDIO"], system_instruction=SIM_PROMPT.format(persona=persona["persona"].strip()), tools=[HANG_UP],
        input_audio_transcription=types.AudioTranscriptionConfig(), output_audio_transcription=types.AudioTranscriptionConfig(),
        speech_config=types.SpeechConfig(voice_config=types.VoiceConfig(prebuilt_voice_config=types.PrebuiltVoiceConfig(voice_name=persona.get("voice", "Puck")))))
    out_q, in_q, down = bytearray(), bytearray(), Down24to16()
    usage, tx, info = [], [], {"agent_end": None, "hung_up": False, "agent_msgs": [], "error": None}
    stop = asyncio.Event(); t0 = time.monotonic(); hangup_req = asyncio.Event()
    now = lambda: round(time.monotonic() - t0, 2)
    try:
        async with websockets.connect(url, max_size=2 ** 22) as ws, client.aio.live.connect(model=model, config=cfg) as s:
            await ws.send(json.dumps({"type": "start", "call_id": call_id, "lead": lead}))
            async def agent_rx():
                try:
                    async for m in ws:
                        if isinstance(m, bytes): in_q.extend(m)
                        else:
                            d = json.loads(m); info["agent_msgs"].append({"t": now(), **d})
                            if d.get("type") == "end": info["agent_end"] = d.get("outcome"); stop.set()
                except Exception: pass
                stop.set()
            async def sim_rx():
                try:
                    while not stop.is_set():
                        async for m in s.receive():
                            if m.usage_metadata: usage.append(m.usage_metadata.model_dump(mode="json", by_alias=True, exclude_none=True))
                            sc = m.server_content
                            if sc:
                                if sc.model_turn:
                                    for p in sc.model_turn.parts or []:
                                        if p.inline_data: out_q.extend(down.push(p.inline_data.data))
                                if sc.interrupted: out_q.clear()            # the customer stops talking when she talks over him
                                if sc.output_transcription and sc.output_transcription.text: tx.append(("customer", now(), sc.output_transcription.text))
                                if sc.input_transcription and sc.input_transcription.text: tx.append(("heard", now(), sc.input_transcription.text))
                            if m.tool_call:
                                frs = []
                                for fc in m.tool_call.function_calls or []:
                                    if fc.name == "hang_up": hangup_req.set()
                                    frs.append(types.FunctionResponse(id=fc.id, name=fc.name, response={"status": "ok"}))
                                await s.send_tool_response(function_responses=frs)
                except Exception as e:
                    if not stop.is_set(): info["error"] = f"sim_rx {type(e).__name__}: {str(e)[:200]}"; stop.set()
            async def line_to_agent():           # the customer's mouth -> agent, 20 ms frames, silence when quiet
                nxt = time.monotonic()
                while not stop.is_set():
                    frame = bytes(out_q[:640]); del out_q[:640]
                    try: await ws.send(frame.ljust(640, b"\0"))
                    except Exception: return
                    nxt += 0.02; await asyncio.sleep(max(0, nxt - time.monotonic()))
            async def line_to_sim():             # the agent's voice -> customer's ear, with silence between so end-of-speech is detected
                nxt = time.monotonic()
                while not stop.is_set():
                    frame = bytes(in_q[:640]); del in_q[:640]
                    try: await s.send_realtime_input(audio=types.Blob(data=frame.ljust(640, b"\0"), mime_type="audio/pcm;rate=16000"))
                    except Exception: return
                    nxt += 0.02; await asyncio.sleep(max(0, nxt - time.monotonic()))
            tasks = [asyncio.create_task(f()) for f in (agent_rx, sim_rx, line_to_agent, line_to_sim)]
            await s.send_realtime_input(text="[Your phone rings. You pick up.]")
            try:
                async def hang_watch():
                    await hangup_req.wait()
                    for _ in range(300):                       # let his goodbye finish playing
                        await asyncio.sleep(0.02)
                        if not out_q: break
                    await asyncio.sleep(0.6)
                    info["hung_up"] = True
                    try: await ws.send(json.dumps({"type": "hangup"}))
                    except Exception: pass
                    await asyncio.sleep(0.3); stop.set()
                tasks.append(asyncio.create_task(hang_watch()))
                await asyncio.wait_for(stop.wait(), max_s)
            except asyncio.TimeoutError:
                info["error"] = f"timeout after {max_s}s"
                try: await ws.send(json.dumps({"type": "hangup"}))
                except Exception: pass
            for t in tasks: t.cancel()
    except Exception as e:
        info["error"] = f"{type(e).__name__}: {str(e)[:300]}"
    return {"call_id": call_id, "model": model, "duration_s": now(), "info": info, "customer_transcript": [{"who": w, "t": t, "text": x} for w, t, x in tx], "usage": usage}
