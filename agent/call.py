import asyncio, json, os, re, time, uuid, hashlib
from google.genai import types
from .audio import SR, Down24to16, EnergyVAD, CallerTrack, stereo_wav
from .playout import Playout
from .link import GeminiLink
from .prompt import build_system_prompt
from .translit import devanagari_to_roman
from . import tools as tools_mod, pricing
from .versions import ROOT

KICK_TEXT = "[Call connected. Greet the customer now.]"   # harness trigger, not part of the prompt text
WRAPUP_TEXT = "[Time limit: this call must end now. In one short sentence say the agreed next step, say goodbye, and call end_call.]"   # harness trigger
QUOTA_MARKERS = ("RESOURCE_EXHAUSTED", "429", "1011", "quota", "rate limit", "rate-limit", "exhausted")
def is_quota_error(text): return any(m.lower() in (text or "").lower() for m in QUOTA_MARKERS)
APOLOGY = os.path.join(ROOT, "assets", "apology_16k.pcm")

def safe_call_id(cid):
    return cid if isinstance(cid, str) and re.fullmatch(r"[A-Za-z0-9_-][A-Za-z0-9_.-]{0,63}", cid) else uuid.uuid4().hex[:12]

class ATurn:
    def __init__(self, tid): self.id, self.chunks, self.recv, self.closed, self.cut = tid, [], 0, False, False

class Call:
    def __init__(self, ws, start_msg, cfg, client, calls_dir):
        self.ws, self.cfg, self.calls_dir = ws, cfg, calls_dir
        self.call_id = safe_call_id(start_msg.get("call_id"))
        self.lead = start_msg.get("lead") if isinstance(start_msg.get("lead"), dict) else {}
        self.t0 = time.monotonic(); self.wall0 = time.time(); self.last_voice_s = 0.0
        self.system_prompt, self.prompt_sha = build_system_prompt(cfg, self.lead)
        self.link = GeminiLink(client, cfg, self.system_prompt, self._on_message, self._on_link_closed)
        self.playout = Playout(cfg.get("playout_lead_s", 0.25)); self.down = Down24to16()
        self.vad = EnergyVAD(); self.caller_track = CallerTrack()
        self.events, self.usage, self.usage_index, self.tool_log = [], [], [], []
        self.turns, self.caller_turns, self.open_turn, self._tid = [], [], None, 0
        self.caller_pending = []           # [(text, t_ms)]
        self.outcome = None; self.wrapup = False; self.hung_up = False; self.ending = False; self.finalized = False
        self.heard_speech = False; self.model_spoke = False; self.last_sent_ms = 0
        self.log("caller->agent", start_msg)
        self.tasks = []; self.done = asyncio.Event(); self.reconnect_fails = 0
        self.ready = False; self.pre_buf = []; self.up_q = asyncio.Queue(maxsize=3000)

    # ---- clock / logging
    def now_s(self): return time.monotonic() - self.t0
    def ms(self): return int(self.now_s() * 1000)
    def log(self, direction, msg): self.events.append({"t_ms": self.ms(), "dir": direction, "msg": msg})
    async def send_json(self, obj):
        try: await self.ws.send(json.dumps(obj))
        except Exception: return
        self.log("agent->caller", obj)

    # ---- main
    async def run(self):
        try:
            self.tasks = [asyncio.create_task(self._pacer()), asyncio.create_task(self._connect()), asyncio.create_task(self._watchdog()), asyncio.create_task(self._uplink())]
            async for msg in self.ws:
                if isinstance(msg, (bytes, bytearray)): await self._on_caller_audio(bytes(msg))
                elif len(msg) > 65536: continue
                else:
                    try: d = json.loads(msg)
                    except Exception: continue
                    if isinstance(d, dict) and d.get("type") == "hangup":
                        self.log("caller->agent", d); self.hung_up = True; break
        except Exception as e:
            self.tool_log.append({"t_ms": self.ms(), "error": f"run: {type(e).__name__}: {e}"})
        finally:
            await self.finalize()

    async def _connect(self):
        """Connect to Gemini while the caller line is already being read and recorded."""
        if not await self.link.connect():
            errs = [a.get("error", "") for a in self.link.attempts if not a.get("ok")]
            if errs and all(is_quota_error(e) for e in errs): await self._quota_fail("connect: " + errs[-1])
            else: await self._fail("error_no_model_available")
            return
        self.ready = True
        for f in self.pre_buf: await self.up_q.put(f)              # what the caller said while we were connecting
        self.pre_buf = []
        await asyncio.sleep(max(0.0, self.cfg.get("greet_trigger_s", 1.0) - self.now_s()))
        await self.link.send_text(KICK_TEXT)                       # Ria speaks first

    async def _uplink(self):
        while True:
            await self.link.send_audio(await self.up_q.get())

    async def _on_caller_audio(self, frame):
        t = self.now_s()
        self.caller_track.add(frame, t)
        if len(frame) > 16000 or len(frame) % 2: return            # oversized/odd frames are not real 16 kHz PCM16 audio
        speaking = self.vad.update(frame, t * 1000)
        if speaking: self.heard_speech = True; self.last_voice_s = t
        if self.cfg.get("forward_silence", True) or speaking or self.vad.in_hangover(t * 1000) or t * 1000 - self.last_sent_ms > 5000:
            self.last_sent_ms = t * 1000
            if self.ready:
                try: self.up_q.put_nowait(frame)
                except asyncio.QueueFull: pass
            elif len(self.pre_buf) < 1000: self.pre_buf.append(frame)

    async def _watchdog(self):
        """Limits: graceful wrap-up at WRAPUP_SECONDS (default 12 min; Ria states the next step and ends, outcome time_limit), hard stop at max_call_seconds (default 20 min, outcome timeout),
        idle caller, and an OPTIONAL running-cost cap that is only active when MAX_CALL_COST_USD is set."""
        max_s = self.cfg.get("max_call_seconds", 1200); wrap_s = float(os.environ.get("WRAPUP_SECONDS", self.cfg.get("wrapup_seconds", 720)))
        max_cost = float(os.environ.get("MAX_CALL_COST_USD", "0") or 0); max_quiet = float(os.environ.get("MAX_CALLER_SILENCE_S", "90"))
        while not self.ending:
            await asyncio.sleep(1.0)
            if self.now_s() > max_s: return self.request_end("timeout")
            if wrap_s and not self.wrapup and self.now_s() > wrap_s and self.ready:
                self.wrapup = True; self.log("agent", {"wrapup_at_s": round(self.now_s(), 1)}); await self.link.send_text(WRAPUP_TEXT)
                self.wrapup_deadline = self.now_s() + float(os.environ.get("WRAPUP_GRACE_S", "45"))
            if self.wrapup and not self.ending and self.now_s() > getattr(self, "wrapup_deadline", 1e9): return self.request_end("time_limit")
            if max_cost and self.usage:
                try:
                    c = pricing.cost_variants([{"model": x["model"], "usage": u} for u, x in zip(self.usage, self.usage_index)], time.strftime("%Y-%m-%d", time.gmtime(self.wall0)))["conservative"]
                    if c and c > max_cost: self.log("agent", {"cost_limit_usd": round(c, 3)}); return self.request_end("cost_limit")
                except Exception: pass
            if max_quiet and self.now_s() - self.last_voice_s > max_quiet: return self.request_end("caller_silent")

    async def _pacer(self):
        try:
            while True:
                for f in self.playout.pump(self.now_s()):
                    try: await self.ws.send(f)
                    except Exception: return
                await asyncio.sleep(0.01)
        except asyncio.CancelledError: pass

    # ---- Gemini messages
    async def _on_message(self, m):
        if m.usage_metadata:
            raw = m.usage_metadata.model_dump(mode="json", by_alias=True, exclude_none=True)   # wire names, unchanged
            self.usage.append(raw); self.usage_index.append({"i": len(self.usage) - 1, "t_ms": self.ms(), "model": self.link.model})
        if m.session_resumption_update and m.session_resumption_update.resumable and m.session_resumption_update.new_handle:
            self.link.handle = m.session_resumption_update.new_handle
        if m.go_away:
            self.log("gemini->agent", {"go_away": str(m.go_away.time_left)}); asyncio.create_task(self._reconnect("go_away"))
        if m.tool_call: await self._on_tool_call(m.tool_call)
        sc = m.server_content
        if not sc: return
        if sc.model_turn:
            for p in sc.model_turn.parts or []:
                if p.inline_data and p.inline_data.data: self._on_ria_audio(p.inline_data.data)
        if sc.input_transcription and sc.input_transcription.text:
            self.caller_pending.append((sc.input_transcription.text, self.ms()))
        if sc.output_transcription and sc.output_transcription.text and not (self.ending and self.open_turn is None):
            self._ensure_turn().chunks.append((sc.output_transcription.text, self.open_turn.recv))
        if sc.interrupted: await self._on_interrupted()
        if sc.generation_complete or sc.turn_complete: self._close_turn()

    def _ensure_turn(self):
        if self.open_turn is None:
            self._flush_caller()
            self._tid += 1; self.open_turn = ATurn(self._tid); self.turns.append(self.open_turn)
        return self.open_turn

    def _on_ria_audio(self, pcm24):
        if self.ending and self.open_turn is None: return      # after end_call a new turn is only a repeated goodbye: drop it
        self.model_spoke = True
        t = self._ensure_turn(); pcm = self.down.push(pcm24)
        t.recv += len(pcm) // 2; self.playout.push(t.id, pcm)

    def _close_turn(self):
        if self.open_turn is not None and not self.open_turn.closed:
            self.open_turn.closed = True; self.playout.close_turn(self.open_turn.id)
        self.open_turn = None

    async def _on_interrupted(self):
        cut = self.playout.clear(self.now_s())
        for t in self.turns:
            if t.id in cut: t.cut = True
        self.open_turn = None
        await self.send_json({"type": "clear"})

    async def _on_tool_call(self, tc):
        frs = []
        for fc in tc.function_calls or []:
            args = dict(fc.args or {})
            try: resp = await tools_mod.execute(self, fc.name, args)
            except Exception as e: resp = {"error": f"{type(e).__name__}: {e}"}
            self.tool_log.append({"t_ms": self.ms(), "name": fc.name, "args": args, "response": resp})
            frs.append(types.FunctionResponse(id=fc.id, name=fc.name, response=resp))
        frs = [f for f in frs if f.name != "end_call"]          # answering end_call makes the model say a second goodbye
        if frs: await self.link.send_tool_response(frs)

    # ---- connection problems
    async def _reconnect(self, why):
        ok = await self.link.reconnect(why)
        self.log("agent", {"reconnect": why, "ok": ok})
        if not ok and not self.ending: await self._fail("error_gemini_disconnect")

    async def _on_link_closed(self, exc):
        self.log("gemini->agent", {"closed": f"{type(exc).__name__}: {str(exc)[:200]}"})
        if self.ending or self.finalized: return
        if is_quota_error(f"{type(exc).__name__}: {exc}"): return await self._quota_fail(f"{type(exc).__name__}: {str(exc)[:200]}")
        self.reconnect_fails += 1
        if self.reconnect_fails > 2: await self._fail("error_gemini_disconnect")
        else: await self._reconnect("dropped")

    # ---- ending
    def request_end(self, outcome):
        if self.ending: return
        if self.wrapup and outcome not in ("timeout", "caller_silent"): outcome = "time_limit"      # we asked her to wrap up: the call ended because of the time limit
        self.ending = True; self.outcome = outcome
        self.tasks.append(asyncio.create_task(self._end_flow(outcome)))

    async def _end_flow(self, outcome):
        deadline = time.monotonic() + 15; stable = None
        await asyncio.sleep(0.3)
        while time.monotonic() < deadline:
            if self.open_turn is None and self.playout.idle(self.now_s()):
                stable = stable or time.monotonic()
                if time.monotonic() - stable > 1.2: break
            else: stable = None
            await asyncio.sleep(0.05)
        await self.send_json({"type": "end", "outcome": outcome})
        try: await self.ws.close()
        except Exception: pass

    async def _quota_fail(self, detail):
        msg = "Gemini API quota exhausted (free tier limit)"
        print(f"[agent] {msg}: {detail}", flush=True); self.log("agent", {"provider_quota_exhausted": msg, "detail": detail})
        await self._fail("provider_quota_exhausted")

    async def _fail(self, outcome):
        if self.ending: return
        self.ending = True; self.outcome = outcome
        try:
            pcm = open(APOLOGY, "rb").read(); self._tid += 1
            self.playout.push(self._tid, pcm); self.playout.close_turn(self._tid)
            self.turns.append(ATurn(self._tid)); self.turns[-1].chunks = [("[apology audio] Maaf kijiye, abhi technical problem aa gayi hai. Main aapko thodi der mein dobara call karti hoon.", 0)]
            self.turns[-1].recv = len(pcm) // 2; self.turns[-1].closed = True
        except Exception: pass
        if not self.tasks: self.tasks = [asyncio.create_task(self._pacer())]
        await self._end_flow(outcome)

    # ---- transcript + logs
    def _flush_caller(self):
        if not self.caller_pending: return
        text = "".join(t for t, _ in self.caller_pending).strip(); arrive = self.caller_pending[0][1]; self.caller_pending = []
        segs = self.vad.take_segments(self.now_s() * 1000)
        start, end = (segs[0][0], segs[-1][1]) if segs else (arrive, arrive)
        if text: self.caller_turns.append({"role": "caller", "text": devanagari_to_roman(text), "text_raw": text, "start_ms": int(start), "end_ms": int(end)})

    def _transcript(self, end_s):
        self._flush_caller(); out = list(self.caller_turns)
        for t in self.turns:
            if t.id not in self.playout.turn_first: continue
            heard = self.playout.turn_sent.get(t.id, 0); keep, prev = [], 0
            for text, pos in t.chunks:
                if not t.cut or prev < heard: keep.append(text)
                prev = pos
            raw = "".join(keep).strip()
            if not raw: continue
            out.append({"role": "agent", "text": devanagari_to_roman(raw), "text_raw": raw,
                        "start_ms": int(self.playout.turn_first[t.id] * 1000), "end_ms": int(self.playout.turn_end.get(t.id, end_s) * 1000),
                        **({"cut_by_interruption": True} if t.cut else {})})
        return sorted(out, key=lambda x: (x["start_ms"], x["role"] != "caller"))

    async def finalize(self):
        if self.finalized: return
        self.finalized = True
        end_s = self.now_s()
        for t in self.tasks: t.cancel()
        try: self._write_logs(end_s)
        except Exception as e:                                          # never lose the call: write a minimal log
            d = os.path.join(self.calls_dir, self.call_id); os.makedirs(d, exist_ok=True)
            with open(os.path.join(d, "call.json"), "w") as f: json.dump({"call_id": self.call_id, "version": self.cfg.get("name"), "duration_s": round(end_s, 2), "models": self.link.models_used, "transcript": [],
                       "events": self.events, "usage": self.usage, "cost_usd": None, "log_error": f"{type(e).__name__}: {e}"}, f, indent=1, default=str)
        try: await asyncio.wait_for(self.link.close(), 3)
        except Exception: pass
        try: await asyncio.wait_for(self.ws.close(), 2)
        except Exception: pass

    def _write_logs(self, end_s):
        self.playout.clear(end_s)           # anything still unplayed when the line closed was never heard
        d = os.path.join(self.calls_dir, self.call_id); os.makedirs(d, exist_ok=True)
        with open(os.path.join(d, "audio.wav"), "wb") as f: f.write(stereo_wav(bytes(self.caller_track.buf), self.playout.render(), end_s))
        entries = [{"model": x["model"], "usage": u} for u, x in zip(self.usage, self.usage_index)]
        try: cr = pricing.cost_report(entries, time.strftime("%Y-%m-%d", time.gmtime(self.wall0)))
        except Exception as e: cr = {"error": str(e), "usd": {"high": None, "low": None}}
        try: cost_var = pricing.cost_variants(entries, time.strftime("%Y-%m-%d", time.gmtime(self.wall0)))
        except Exception as e: cost_var = {"error": str(e)}
        call = {"call_id": self.call_id, "version": self.cfg["name"], "duration_s": round(end_s, 2), "models": self.link.models_used,
                "model_attempts": self.link.attempts, "outcome": self.outcome or ("caller_hangup" if self.hung_up else "connection_closed"),
                "started_at": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime(self.wall0)),
                "caller_audio_s": round(len(self.caller_track.buf) / 2 / SR, 2), "transcript": self._transcript(end_s), "events": self.events, "usage": self.usage, "usage_index": self.usage_index,
                "cost_usd": cr["usd"]["high"], "cost_usd_low": cr["usd"]["low"], "cost_detail": cr, "cost_variants": cost_var,
                "tool_calls": self.tool_log, "lead": self.lead, "prompt_sha256_16": self.prompt_sha,
                "config": {k: v for k, v in self.cfg.items() if not k.startswith("_")}}
        tmp = os.path.join(d, "call.json.tmp")
        with open(tmp, "w", encoding="utf-8") as f: json.dump(call, f, indent=1, ensure_ascii=False, default=str)
        os.replace(tmp, os.path.join(d, "call.json"))      # atomic: a reader never sees half a file
