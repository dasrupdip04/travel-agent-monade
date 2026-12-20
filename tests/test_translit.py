import sys, unittest; sys.path.insert(0, ".")
from agent.translit import devanagari_to_roman as r, parse_amounts as p

class T(unittest.TestCase):
    def test_amounts_roman(self):
        self.assertEqual(p("total do lakh atharah hazaar chhe sau rupaye hai"), [218600])
        self.assertEqual(p("paanch lakh tak budget hai"), [500000])
        self.assertEqual(p("dedh lakh"), [150000]); self.assertEqual(p("dhai lakh"), [250000])
        self.assertEqual(p("ek lakh teen hazaar"), [103000])
        self.assertEqual(p("chaar lakh sattais hazaar"), [427000])
        self.assertEqual(p("unnis hazaar"), [19000])
        self.assertEqual(p("sawa lakh"), [125000])
    def test_amounts_digits(self):
        self.assertEqual(p("₹2,18,600 per person"), [218600]); self.assertEqual(p("2.5 lakh"), [250000])
        self.assertEqual(p("Rs 4,59,000 total aur 2,06,000 abhi"), [459000, 206000])
        self.assertEqual(p("5 lakh"), [500000])
    def test_amounts_devanagari(self):
        self.assertEqual(p("दो लाख अठारह हज़ार छह सौ"), [218600])
        self.assertEqual(p("बजट 5 लाख तक है"), [500000]); self.assertEqual(p("डेढ़ लाख"), [150000])
        self.assertEqual(p("एक लाख तीन हज़ार"), [103000])
    def test_no_false_amounts(self):
        self.assertEqual(p("haan do log hain, ek minute ruko"), [])
    def test_translit(self):
        self.assertEqual(r("हेलो रोहन! मैं रिया बात कर रही हूँ"), "helo Rohan! main Ria baat kar rahi hoon")
        self.assertEqual(r("बजट 5 लाख तक है बस।"), "budget 5 lakh tak hai bas.")
        self.assertEqual(r("दो लाख अठारह हज़ार"), "do lakh atharah hazaar")
        self.assertEqual(r("already roman Paris 2,18,600"), "already roman Paris 2,18,600")
        self.assertEqual(r("पच्चीस"), "pachchis")
unittest.main()
