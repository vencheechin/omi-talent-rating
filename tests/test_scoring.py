import os
import sys
import unittest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "server"))
import scoring  # noqa: E402

M = ["M%d" % i for i in range(1, 13)]      # V3.0: 12 Mindset
P = ["P%d" % i for i in range(1, 7)]       # 6 Passion
A = ["A%d" % i for i in range(1, 9)]       # 8 Ability (A9 removed)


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
        self.assertEqual(scoring.level(3.0), "MEDIUM")          # HQ 17 Dec 2026: Medium from 3.00
        self.assertEqual(scoring.level(2.99), "LOW")
        self.assertIsNone(scoring.level(None))


class Culture(unittest.TestCase):
    def test_six_culture_scores(self):
        self.assertEqual([d for d, _ in scoring.CULTURE_DIMENSIONS],
                         ["ALTRUISM", "GRATITUDE", "GROWTH_MINDSET", "NVC", "LONG_TERM_THINKING", "CULTURE_INFLUENCE"])
        r = make(3, 3, 3, M1=5, M2=4, M3=2, M4=2, M5=5, M6=5, M7=1, M8=4, M9=4, M10=3, M11=5, M12=None)
        c = {k: v["score"] for k, v in scoring.culture_scores(r).items()}
        self.assertEqual(c, {"ALTRUISM": 4.5, "GRATITUDE": 2, "GROWTH_MINDSET": 5, "NVC": 2.5,
                             "LONG_TERM_THINKING": 3.5, "CULTURE_INFLUENCE": 5})

    def test_not_observed_excluded(self):
        r = make(4, 4, 4, M7=None, M8=2)
        c = scoring.culture_scores(r)
        self.assertEqual(c["NVC"]["score"], 2)
        self.assertEqual(c["NVC"]["items_rated"], 1)
        r = make(4, 4, 4, M7=None, M8=None)
        self.assertIsNone(scoring.culture_scores(r)["NVC"]["score"])      # shown as Insufficient Data

    def test_talent_averages(self):
        r = make(4, 4, 4, M1=5, M12=None, P6=None, A8=2)
        t = scoring.talent_scores(r)
        self.assertAlmostEqual(t["mindset"], (5 + 4 * 10) / 11)
        self.assertEqual(t["passion"], 4)
        self.assertAlmostEqual(t["ability"], (4 * 7 + 2) / 8)

    def test_unrounded_classification(self):
        r = make(4, 4, 4, M1=5, M2=5)                     # 50 / 12 = 4.1667, displays 4.2 but is Medium
        t = scoring.talent_scores(r)
        self.assertEqual(round(t["mindset"], 1), 4.2)
        self.assertEqual(t["mindset_level"], "MEDIUM")


class Bands(unittest.TestCase):
    def test_bands(self):
        cases = {1.0: "LOW", 1.99: "LOW", 2.0: "MID_LOW", 2.9: "MID_LOW", 3.0: "MID", 3.95: "MID",
                 4.0: "MID_HIGH", 4.99: "MID_HIGH", 5.0: "HIGH"}
        for v, b in cases.items():
            self.assertEqual(scoring.band(v), b, v)
        self.assertIsNone(scoring.band(None))


class NineBox(unittest.TestCase):
    def box(self, r):
        return scoring.score_assessment(r)["nine_box"]["box"]

    def test_core_talent(self):
        self.assertEqual(self.box(make(5, 5, 5)), "CORE_TALENT")

    def test_core_requires_passion(self):
        self.assertEqual(self.box(make(5, 4, 5)), scoring.CORE_FALLBACK_BOX)

    def test_core_requires_a8(self):
        self.assertEqual(scoring.CORE_DEV_ITEM, "A8")
        self.assertEqual(self.box(make(5, 5, 5, A8=3)), scoring.CORE_FALLBACK_BOX)
        self.assertEqual(self.box(make(5, 5, 5, A8=None)), scoring.CORE_FALLBACK_BOX)
        res = scoring.score_assessment(make(5, 5, 5, A8=3))
        self.assertEqual(res["nine_box"]["core_gate_fail_reasons"], ["A8"])
        self.assertEqual(self.box(make(5, 5, 5, A9=1)), "CORE_TALENT")     # A9 no longer exists

    def test_core_blocked_by_severe_culture_risk(self):
        res = scoring.score_assessment(make(5, 5, 5, M2=1))   # mindset avg 4.67 still High
        self.assertTrue(res["risk"]["severe"])
        self.assertEqual(res["nine_box"]["box"], scoring.CORE_FALLBACK_BOX)
        self.assertIn("SEVERE_CULTURE_RISK", res["nine_box"]["core_gate_fail_reasons"])

    def test_grid(self):
        self.assertEqual(self.box(make(4, 4, 4)), "RELIABLE_MEMBER")
        self.assertEqual(self.box(make(5, 5, 2)), "SEEDLING")
        self.assertEqual(self.box(make(5, 5, 3)), "POTENTIAL_STOCK")   # 3.00 is Medium since 17 Dec 2026
        self.assertEqual(self.box(make(5, 5, 4)), "POTENTIAL_STOCK")
        self.assertEqual(self.box(make(4, 4, 5)), "MAIN_FORCE")
        self.assertEqual(self.box(make(4, 4, 2)), "LEARNER")
        self.assertEqual(self.box(make(2, 4, 5)), "HIGH_RISK_TALENT")
        self.assertEqual(self.box(make(2, 3, 4)), "CLOCK_IN_GROUP")
        self.assertEqual(self.box(make(3, 3, 4)), "RELIABLE_MEMBER")
        self.assertEqual(self.box(make(2, 2, 2)), "MISMATCH_TALENT")

    def test_boundary_4_2(self):
        # 5 rated Mindset items averaging exactly 4.2 (others N/O): the boundary counts as High
        r = make(None, 5, 5, M1=5, M2=5, M3=4, M4=4, M5=3)
        self.assertEqual(scoring.score_assessment(r)["talent"]["mindset"], 4.2)
        self.assertEqual(self.box(r), "CORE_TALENT")

    def test_all_not_observed(self):
        r = make(None, None, None)
        self.assertIsNone(self.box(r))


if __name__ == "__main__":
    unittest.main()
