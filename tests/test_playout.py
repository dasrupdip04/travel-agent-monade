import sys, unittest; sys.path.insert(0, ".")
from agent.playout import Playout
from agent.audio import SR

def pcm(sec): return b"\x01\x00" * int(SR * sec)
def run(p, t0, t1, step=0.01):
    """Pump the way the server loop does (every 10 ms); returns seconds of audio sent."""
    sent, t = 0.0, t0
    while t <= t1 + 1e-9:
        sent += sum(len(f) for f in p.pump(t)) / 2 / SR; t += step
    return sent

class T(unittest.TestCase):
    def test_paces_at_1x_with_lead(self):
        p = Playout(lead_s=0.25); p.push(1, pcm(2.0)); p.close_turn(1)
        self.assertAlmostEqual(run(p, 0.0, 0.0), 0.26, delta=0.03)         # only the lead goes out at t=0
        self.assertAlmostEqual(run(p, 0.01, 1.0), 1.0, delta=0.05)         # then ~1 s of audio per second
        run(p, 1.01, 3.0)
        self.assertAlmostEqual(p.turn_end[1], 2.0, delta=0.02)             # last sample finishes playing at ~2.0 s
    def test_clear_cuts_to_heard(self):
        p = Playout(lead_s=0.25); p.push(1, pcm(3.0)); p.close_turn(1)
        run(p, 0.0, 1.0)                                                    # ~1.26 s sent, 1.0 s heard
        cut = p.clear(1.0)
        self.assertIn(1, cut)
        self.assertAlmostEqual(p.turn_sent[1] / SR, 1.0, delta=0.02)
        self.assertAlmostEqual(p.turn_end[1], 1.0, delta=0.001)
        self.assertEqual(len(p.q), 0)
        self.assertAlmostEqual(len(p.render()) / 2 / SR, 1.0, delta=0.02)   # right channel = only what was heard
    def test_gap_starts_new_burst(self):
        p = Playout(); p.push(1, pcm(0.5)); run(p, 0.0, 0.7)
        p.push(2, pcm(0.5)); run(p, 5.0, 5.6)
        self.assertAlmostEqual(p.turn_first[2], 5.0, delta=0.011)
        self.assertGreater(len(p.render()) / 2 / SR, 5.4)
unittest.main()
