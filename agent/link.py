"""One logical Gemini Live connection: model fallback chain, resumption, reconnect on GoAway / drop."""
import asyncio, time
from contextlib import AsyncExitStack
from google.genai import types
from . import tools as tools_mod, quota

class GeminiLink:
    def __init__(self, client, cfg, system_prompt, on_message, on_closed):
        self.client, self.cfg, self.system_prompt = client, cfg, system_prompt
        self.on_message, self.on_closed = on_message, on_closed
        self.sess = self.stack = self.rx = None
        self.model = None; self.handle = None; self.attempts = []; self.models_used = []
        self.closing = False; self.reconnecting = False

    def build_config(self, handle=None):
        c = self.cfg
        kw = dict(
            response_modalities=["AUDIO"], system_instruction=self.system_prompt, tools=tools_mod.declarations(),
            speech_config=types.SpeechConfig(voice_config=types.VoiceConfig(prebuilt_voice_config=types.PrebuiltVoiceConfig(voice_name=c["voice"]))),
            session_resumption=types.SessionResumptionConfig(handle=handle))
        if c.get("transcription", True):
            kw["input_audio_transcription"] = types.AudioTranscriptionConfig()
            kw["output_audio_transcription"] = types.AudioTranscriptionConfig()
        if c.get("context_compression"):
            kw["context_window_compression"] = types.ContextWindowCompressionConfig(sliding_window=types.SlidingWindow())
        if c.get("vad_end_sensitivity") or c.get("vad_silence_ms"):
            aad = {}
            if c.get("vad_end_sensitivity"): aad["end_of_speech_sensitivity"] = getattr(types.EndSensitivity, "END_SENSITIVITY_" + c["vad_end_sensitivity"].upper())
            if c.get("vad_silence_ms"): aad["silence_duration_ms"] = int(c["vad_silence_ms"])
            kw["realtime_input_config"] = types.RealtimeInputConfig(automatic_activity_detection=types.AutomaticActivityDetection(**aad))
        if c.get("thinking_level"):
            kw["thinking_config"] = types.ThinkingConfig(thinking_level=c["thinking_level"])
        return types.LiveConnectConfig(**kw)

    async def _open(self, model, handle):
        stack = AsyncExitStack()
        try:
            sess = await stack.enter_async_context(self.client.aio.live.connect(model=model, config=self.build_config(handle)))
            quota.log(model, "live_session", "agent", True)
        except BaseException as e:
            quota.log(model, "live_session", "agent", False, str(e)); await stack.aclose(); raise
        return stack, sess

    async def _connect(self, handle=None):
        chain = list(self.cfg["model_chain"])
        if handle and self.model in chain: chain = [self.model] + [m for m in chain if m != self.model]
        for model in chain:
            try:
                stack, sess = await self._open(model, handle if model == self.model else None)
                self.attempts.append({"model": model, "ok": True, "t": round(time.time(), 3)})
                return model, stack, sess
            except Exception as e:      # quota / 429 / 503 / 404 / anything: try the next model
                self.attempts.append({"model": model, "ok": False, "error": f"{type(e).__name__}: {str(e)[:200]}", "t": round(time.time(), 3)})
        return None

    async def connect(self):
        got = await self._connect(None)
        if not got: return False
        self.model, self.stack, self.sess = got
        if self.model not in self.models_used: self.models_used.append(self.model)
        self.rx = asyncio.create_task(self._rx(self.sess)); return True

    async def reconnect(self, reason=""):
        if self.reconnecting or self.closing: return self.sess is not None
        self.reconnecting = True
        try:
            got = await self._connect(self.handle)
            if not got: return False
            old_stack, old_rx = self.stack, self.rx
            self.model, self.stack, self.sess = got
            if self.model not in self.models_used: self.models_used.append(self.model)
            self.rx = asyncio.create_task(self._rx(self.sess))
            await asyncio.sleep(0.2)                       # let in-flight messages from the old session drain
            if old_rx: old_rx.cancel()
            try: await old_stack.aclose()
            except Exception: pass
            return True
        finally: self.reconnecting = False

    async def _rx(self, sess):
        empty = 0
        try:
            while True:
                n = 0
                async for m in sess.receive():          # receive() ends after every turn_complete: loop it
                    n += 1
                    if sess is not self.sess: return
                    await self.on_message(m)
                empty = empty + 1 if n == 0 else 0
                if empty > 100: raise ConnectionError("receive() yields nothing")
                if n == 0: await asyncio.sleep(0.05)
        except asyncio.CancelledError: raise
        except Exception as e:
            if sess is self.sess and not self.closing: await self.on_closed(e)

    async def send_audio(self, pcm):
        if self.sess is None or self.reconnecting and False: return
        try: await self.sess.send_realtime_input(audio=types.Blob(data=pcm, mime_type="audio/pcm;rate=16000"))
        except Exception: pass

    async def send_text(self, text):
        if self.sess is None: return
        try: await self.sess.send_realtime_input(text=text)
        except Exception: pass

    async def send_tool_response(self, frs):
        if self.sess is None: return
        try: await self.sess.send_tool_response(function_responses=frs)
        except Exception: pass

    async def close(self):
        self.closing = True
        if self.rx: self.rx.cancel()
        if self.stack:
            try: await self.stack.aclose()
            except Exception: pass
