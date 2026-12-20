import sys, unittest, json; sys.path.insert(0, ".")
from agent import pricing
from agent.versions import load_version
from agent.prompt import build_system_prompt

class T(unittest.TestCase):
    def test_cost_math_and_unlabeled_split(self):
        u = {"promptTokenCount": 1000, "promptTokensDetails": [{"modality": "TEXT", "tokenCount": 400}, {"modality": "AUDIO", "tokenCount": 100}],
             "responseTokenCount": 300, "responseTokensDetails": [{"modality": "AUDIO", "tokenCount": 200}], "thoughtsTokenCount": 50, "totalTokenCount": 1350}
        r = pricing.cost_report([{"model": "gemini-4-live", "usage": u}])
        lab = (400 * .75 + 100 * 3 + 200 * 12 + 50 * 4.5) / 1e6
        self.assertAlmostEqual(r["usd"]["labeled"], lab, 6)
        self.assertEqual(r["tokens"]["prompt_unlabeled"], 500); self.assertEqual(r["tokens"]["response_unlabeled"], 100)
        self.assertAlmostEqual(r["usd"]["unlabeled_high"], (500 * 3 + 100 * 12) / 1e6, 6)   # prompt remainder at audio-in rate
        self.assertAlmostEqual(r["usd"]["unlabeled_low"], (500 * .75 + 100 * 4.5) / 1e6, 6)  # cost_usd_low: remainder at text rate
    def test_snake_case_usage_also_works(self):
        u = {"prompt_token_count": 10, "prompt_tokens_details": [{"modality": "TEXT", "token_count": 10}], "response_token_count": 0, "total_token_count": 10}
        self.assertGreater(pricing.cost_report([{"model": "gemini-live-1", "usage": u}])["usd"]["high"], 0)
    def test_baseline_prompt_is_starter_unchanged(self):
        self.assertEqual(open("versions/baseline/prompt.md", "rb").read(), open("starter_prompt.md", "rb").read())
        text, _ = build_system_prompt(load_version("baseline"), {"Customer first name": "Asha"})
        self.assertTrue(text.startswith(open("starter_prompt.md").read().strip())); self.assertIn("Asha", text)
        self.assertIn("package_details.md", text); self.assertNotIn("Rohan", text.split("Package information:")[0])   # lead is not hardcoded
    def test_final_is_v4_plus_guards(self):
        a, b = load_version("v4"), load_version("final")
        ta, tb = build_system_prompt(a, {})[0], build_system_prompt(b, {})[0]; self.assertTrue(tb.endswith(ta)); self.assertEqual(tb[:-len(ta)].strip(), b["voice_note"]); self.assertTrue(b["validate_actions"]); self.assertFalse(a.get("validate_actions"))
if __name__ == "__main__": unittest.main()
