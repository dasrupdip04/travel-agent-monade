"""Simulates the caller's real-time playback of Ria's audio.
Gemini streams audio roughly in real time but with bursts; the caller plays at 1x. We pace what we send to
~1x with a small lead, remember exactly what was (virtually) heard, and truncate on interruption."""
from collections import deque
from .audio import SR, FRAME_BYTES

class Playout:
    def __init__(self, lead_s=0.25):
        self.lead = lead_s
        self.q = deque()               # (turn_id, bytes | None)  None = end-of-turn sentinel
        self.segs = []                 # played bursts: {"start": s, "pcm": bytearray}
        self.cur = None
        self.sent_log = []             # (turn_id, samples) in send order
        self.turn_sent = {}            # turn_id -> samples sent (heard after truncation)
        self.turn_first = {}           # turn_id -> call time (s) when first sample is heard
        self.turn_end = {}             # turn_id -> call time (s) when the turn's audio finished / was cut

    def _cur_end(self): return self.cur["start"] + len(self.cur["pcm"]) / 2 / SR

    def push(self, turn_id, pcm: bytes):
        for i in range(0, len(pcm), FRAME_BYTES): self.q.append((turn_id, pcm[i:i + FRAME_BYTES]))

    def close_turn(self, turn_id): self.q.append((turn_id, None))

    def pump(self, now):
        """Return the frames that should be sent to the caller at time `now` (seconds since call start)."""
        out = []
        while self.q:
            tid, chunk = self.q[0]
            if chunk is None:
                self.q.popleft(); self.turn_end[tid] = self._cur_end() if self.cur else now; continue
            if self.cur is None or now >= self._cur_end():
                self.cur = {"start": now, "pcm": bytearray()}; self.segs.append(self.cur)
            elif len(self.cur["pcm"]) / 2 / SR > (now - self.cur["start"]) + self.lead:
                break
            self.q.popleft()
            if tid not in self.turn_first: self.turn_first[tid] = self.cur["start"] + len(self.cur["pcm"]) / 2 / SR
            self.cur["pcm"] += chunk; n = len(chunk) // 2
            self.turn_sent[tid] = self.turn_sent.get(tid, 0) + n; self.sent_log.append([tid, n]); out.append(chunk)
        return out

    def idle(self, now): return not self.q and (self.cur is None or now >= self._cur_end())

    def clear(self, now):
        """Caller interrupted (or hung up): drop unsent audio, cut the burst to what was heard.
        Returns turn ids that were cut (heard_samples is in self.turn_sent)."""
        cut = set()
        if self.cur is not None:
            heard = min(len(self.cur["pcm"]) // 2, int(max(0.0, now - self.cur["start"]) * SR))
            unplayed = len(self.cur["pcm"]) // 2 - heard
            del self.cur["pcm"][heard * 2:]
            while unplayed > 0 and self.sent_log:
                tid, n = self.sent_log[-1]; take = min(n, unplayed)
                self.turn_sent[tid] -= take; unplayed -= take; self.sent_log[-1][1] -= take
                if self.sent_log[-1][1] == 0: self.sent_log.pop()
                if tid not in self.turn_end or self.turn_end[tid] > now: cut.add(tid)
        for tid, _ in self.q: cut.add(tid)
        self.q.clear()
        for tid in list(cut) + list(self.turn_first):
            if tid not in self.turn_end or self.turn_end[tid] > now: self.turn_end[tid] = now; cut.add(tid)
        self.cur = None
        return cut

    def render(self) -> bytes:
        """Right channel: Ria exactly as heard, on the call timeline."""
        if not self.segs: return b""
        end = max(int(s["start"] * SR) + len(s["pcm"]) // 2 for s in self.segs)
        buf = bytearray(end * 2)
        for s in self.segs:
            o = int(s["start"] * SR) * 2; buf[o:o + len(s["pcm"])] = s["pcm"]
        return bytes(buf)
