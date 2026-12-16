"""Role standard: minimum Mindset and Passion by position (HQ, 16 Dec 2026)."""
import os
import sys
import unittest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "server"))
import questionnaire as qn  # noqa: E402
import scoring  # noqa: E402


class RoleStandard(unittest.TestCase):
    def test_thresholds(self):
        self.assertTrue(scoring.role_standard("AREA_MANAGER", 4.0, 4.0)["meets"])
        self.assertFalse(scoring.role_standard("HQ_STAFF", 4.5, 3.9)["meets"])
        self.assertTrue(scoring.role_standard("OIC", 3.5, 3.6)["meets"])
        self.assertFalse(scoring.role_standard("OIC", 3.4, 4.0)["meets"])
        self.assertTrue(scoring.role_standard("FOH", 3.0, 3.0)["meets"])
        self.assertFalse(scoring.role_standard("BOH", 2.9, 3.0)["meets"])

    def test_unknown_when_no_scores(self):
        r = scoring.role_standard("FOH", None, None)
        self.assertIsNone(r["meets"])
        self.assertTrue(scoring.role_standard("FOH", None, 3.2)["meets"])

    def test_every_position_has_a_standard(self):
        for code, *_ in qn.POSITIONS:
            self.assertIn(code, qn.ROLE_STANDARD_GROUP)


if __name__ == "__main__":
    unittest.main()
