import wave, io
import numpy as np, soxr

SR = 16000
FRAME_BYTES = 640   # 20 ms of 16 kHz PCM16 mono

class Down24to16:
    """Streaming 24 kHz -> 16 kHz PCM16 resampler (one per call; keeps filter state)."""
    def __init__(self):
        self.rs = soxr.ResampleStream(24000, 16000, 1, dtype="int16")
        self.carry = b""
    def push(self, pcm24: bytes) -> bytes:
        pcm24 = self.carry + pcm24
        n = len(pcm24) // 2 * 2
        self.carry = pcm24[n:]
        if n == 0: return b""
        out = self.rs.resample_chunk(np.frombuffer(pcm24[:n], dtype="<i2"))
        return out.astype("<i2").tobytes()

def resample_all(pcm: bytes, src: int, dst: int) -> bytes:
    if src == dst: return pcm
    a = np.frombuffer(pcm[: len(pcm) // 2 * 2], dtype="<i2")
    return soxr.resample(a, src, dst).astype("<i2").tobytes()

class EnergyVAD:
    """Tiny energy VAD for caller turn timing (not used to decide what Gemini hears unless forward_silence=false)."""
    def __init__(self, threshold=350.0, hangover_ms=500):
        self.th, self.hang = threshold, hangover_ms
        self.speaking = False; self.last_voice_ms = -10**9; self.start_ms = 0
        self.segments = []   # closed (start_ms, end_ms)
    def update(self, frame: bytes, t_ms: float) -> bool:
        a = np.frombuffer(frame[: len(frame) // 2 * 2], dtype="<i2")
        rms = float(np.sqrt(np.mean(a.astype(np.float32) ** 2))) if len(a) else 0.0
        if rms > self.th:
            if not self.speaking: self.speaking = True; self.start_ms = t_ms
            self.last_voice_ms = t_ms
        elif self.speaking and t_ms - self.last_voice_ms > self.hang:
            self.speaking = False; self.segments.append((self.start_ms, self.last_voice_ms))
        return self.speaking
    def in_hangover(self, t_ms): return t_ms - self.last_voice_ms <= 800
    def take_segments(self, t_ms):
        segs = list(self.segments)
        if self.speaking: segs.append((self.start_ms, t_ms))
        self.segments = []
        if self.speaking: self.start_ms = t_ms
        return segs

class CallerTrack:
    """Caller line on the call timeline. The caller streams continuously (silence included), so frames are appended
    contiguously; only a late FIRST frame is padded. (Padding by wall clock double-counts when the server loop stalls.)"""
    def __init__(self): self.buf = bytearray(); self.started = False
    def add(self, frame: bytes, now_s: float):
        if not self.started:
            self.started = True
            if now_s > 0.1: self.buf += b"\x00" * (int(now_s * SR) * 2)
        self.buf += frame

def stereo_wav(left: bytes, right: bytes, total_s: float) -> bytes:
    n = max(len(left), len(right), int(total_s * SR) * 2) // 2
    L = np.zeros(n, dtype="<i2"); R = np.zeros(n, dtype="<i2")
    L[: len(left) // 2] = np.frombuffer(left[: len(left) // 2 * 2], dtype="<i2")
    R[: len(right) // 2] = np.frombuffer(right[: len(right) // 2 * 2], dtype="<i2")
    buf = io.BytesIO()
    with wave.open(buf, "wb") as w:
        w.setnchannels(2); w.setsampwidth(2); w.setframerate(SR)
        w.writeframes(np.column_stack([L, R]).astype("<i2").tobytes())
    return buf.getvalue()
