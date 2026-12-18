import os
import sys
import unittest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "server"))
import three_sixty as ts  # noqa: E402


class Compare(unittest.TestCase):
    def test_group_averages_and_gap(self):
        r = ts.compare({"SELF": [5], "MANAGER": [3], "PEER": [3, 4, None], "DIRECT_REPORT": [2, 3]})
        self.assertEqual(r["groups"]["PEER"]["avg"], 3.5)
        self.assertEqual(r["groups"]["PEER"]["n"], 2)
        self.assertEqual(r["groups"]["DIRECT_REPORT"]["avg"], 2.5)
        # equal weight per group: (3 + 3.5 + 2.5) / 3
        self.assertEqual(r["others"], 3.0)
        self.assertEqual(r["gap"], 2.0)
        self.assertEqual(r["range"], 2.5)
        self.assertEqual(r["finding"], "BLIND_SPOT")

    def test_hidden_strength(self):
        self.assertEqual(ts.compare({"SELF": [3], "MANAGER": [5], "PEER": [4]})["finding"], "HIDDEN_STRENGTH")

    def test_agreed(self):
        self.assertEqual(ts.finding(4.5, 4.4), "AGREED_STRENGTH")
        self.assertEqual(ts.finding(2.9, 2.8), "AGREED_DEVELOPMENT")
        self.assertIsNone(ts.finding(3.0, 2.8))          # 3.00 is Medium (HQ 17 Dec 2026)
        self.assertIsNone(ts.finding(4.0, 3.6))

    def test_missing_self(self):
        r = ts.compare({"MANAGER": [4]})
        self.assertIsNone(r["gap"])
        self.assertIsNone(r["finding"])

    def test_alignment(self):
        items = [{"gap": 0}, {"gap": 1}, {"gap": -1}, {"gap": None}]
        a = ts.alignment(items)
        self.assertEqual(a["items"], 3)
        self.assertEqual(a["score"], round(100 * (1 - (2 / 3) / 4)))
        self.assertEqual(ts.alignment([{"gap": 0}])["band"], "HIGH")
        self.assertIsNone(ts.alignment([])["score"])


if __name__ == "__main__":
    unittest.main()


class GrowthIsSeparate(unittest.TestCase):
    """Section 3.0 must never influence talent scores."""

    def test_scoring_does_not_import_growth(self):
        import scoring
        with open(scoring.__file__, encoding="utf-8") as f:
            self.assertNotIn("growth", f.read().split('"""', 2)[2])

    def test_growth_rules(self):
        import growth
        self.assertEqual(growth.validate("MANAGER", None), {})
        self.assertEqual(growth.validate("PEER", {"core_skill": "AI"}), {"growth": "not_allowed"})
        self.assertEqual(growth.validate("SELF", {}), {})            # V3.1: voluntary, every answer may be skipped
        self.assertEqual(growth.validate("SELF", {"wealth": {"TIME": {"satisfaction": "9"}}}), {"g.TIME.satisfaction": "invalid"})
        ok = {"wealth": {w: {"satisfaction": "3", "progress": "NO_CHANGE", "priority": "LOW"} for w in growth.WEALTH},
              "core_skill": "AI", "current_level": "APPRENTICE", "target_level": "MASTERY",
              "skills": ["AI", "SALES"], "priority_wealth": "TIME", "priority_skill": "AI"}
        self.assertEqual(growth.validate("SELF", ok), {})
        ok["skills"] = growth.DEV_SKILLS[:6]
        self.assertEqual(growth.validate("SELF", ok), {"g.skills": "max_5"})
