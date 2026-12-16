import os
import sys
import unittest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "server"))
import scoring  # noqa: E402

M = ["M1", "M2", "M3", "M4", "M5", "M6"]
P = ["P1", "P2", "P3", "P4", "P5", "P6"]
A = ["A1", "A2", "A3", "A4", "A5", "A6", "A7", "A8", "A9"]


def make(m, p, a, **over):
    r = {}
    r.update({q: m for q in M})
    r.update({q: p for q in P})
    r.update({q: a for q in A})
    r.update(over)
    return r


class Thresholds(unittest.TestCase):
    def test_levels(self):
        self.assertEqual(scoring.level(5.0), "HIGH")
        self.assertEqual(scoring.level(4.2), "HIGH")
        self.assertEqual(scoring.level(4.19), "MEDIUM")
        self.assertEqual(scoring.level(3.2), "MEDIUM")
        self.assertEqual(scoring.level(3.19), "LOW")
        self.assertIsNone(scoring.level(None))


class Culture(unittest.TestCase):
    def test_formulas(self):
        r = make(3, 3, 3, M1=5, M2=4, M4=2, M5=4, M6=5, P1=5, P2=5, P3=1, P4=1, P5=4, P6=2, A7=3, A9=2)
        c = scoring.culture_scores(r)
        self.assertEqual(c["ALTRUISM"]["score"], 5)
        self.assertEqual(c["GRATITUDE"]["score"], 4)
        self.assertEqual(c["NVC"]["score"], 3)
        self.assertEqual(c["LONG_TERM_THINKING"]["score"], 5)
        self.assertEqual(c["CULTURE_INFLUENCE"]["score"], 5)
        self.assertEqual(c["OWNERSHIP"]["score"], 3)
        self.assertEqual(c["VALUE_CREATION"]["score"], 3)
        self.assertEqual(c["TALENT_DEVELOPMENT"]["score"], 2)

    def test_not_observed_excluded(self):
        r = make(4, 4, 4, M4=None, M5=2)
        c = scoring.culture_scores(r)
        self.assertEqual(c["NVC"]["score"], 2)
        self.assertEqual(c["NVC"]["items_rated"], 1)


class NineBox(unittest.TestCase):
    def box(self, r):
        return scoring.score_assessment(r)["nine_box"]["box"]

    def test_core_talent(self):
        self.assertEqual(self.box(make(5, 5, 5)), "CORE_TALENT")

    def test_core_requires_passion(self):
        self.assertEqual(self.box(make(5, 4, 5)), scoring.CORE_FALLBACK_BOX)

    def test_core_requires_a9(self):
        self.assertEqual(self.box(make(5, 5, 5, A9=3)), scoring.CORE_FALLBACK_BOX)
        self.assertEqual(self.box(make(5, 5, 5, A9=None)), scoring.CORE_FALLBACK_BOX)

    def test_core_blocked_by_severe_culture_risk(self):
        res = scoring.score_assessment(make(5, 5, 5, M2=1))   # mindset avg 4.33 still High
        self.assertTrue(res["risk"]["severe"])
        self.assertEqual(res["nine_box"]["box"], scoring.CORE_FALLBACK_BOX)
        self.assertIn("SEVERE_CULTURE_RISK", res["nine_box"]["core_gate_fail_reasons"])

    def test_grid(self):
        self.assertEqual(self.box(make(4, 4, 4)), "RELIABLE_MEMBER")
        self.assertEqual(self.box(make(5, 5, 3)), "SEEDLING")
        self.assertEqual(self.box(make(5, 5, 4)), "POTENTIAL_STOCK")
        self.assertEqual(self.box(make(4, 4, 5)), "MAIN_FORCE")
        self.assertEqual(self.box(make(4, 4, 2)), "LEARNER")
        self.assertEqual(self.box(make(2, 4, 5)), "HIGH_RISK_TALENT")
        self.assertEqual(self.box(make(3, 3, 4)), "CLOCK_IN_GROUP")
        self.assertEqual(self.box(make(2, 2, 2)), "MISMATCH_TALENT")

    def test_boundary_4_2(self):
        # M: 5,5,4,4,4,3.. -> craft average exactly 4.2 over 5 rated items
        r = make(5, 5, 5, M1=5, M2=5, M3=4, M4=4, M5=3, M6=None)
        self.assertEqual(scoring.score_assessment(r)["talent"]["mindset"], 4.2)
        self.assertEqual(self.box(r), "CORE_TALENT")

    def test_all_not_observed(self):
        r = make(None, None, None)
        self.assertIsNone(self.box(r))


if __name__ == "__main__":
    unittest.main()
