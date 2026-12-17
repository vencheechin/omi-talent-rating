"""Every language must define exactly the same keys, and every code used by the
questionnaire / scoring engine must have a label."""
import json
import os
import sys
import unittest

ROOT = os.path.join(os.path.dirname(__file__), "..")
sys.path.insert(0, os.path.join(ROOT, "server"))
import questionnaire as qn  # noqa: E402
import scoring  # noqa: E402


def load(lang):
    with open(os.path.join(ROOT, "i18n", lang + ".json"), encoding="utf-8") as f:
        return json.load(f)


class Parity(unittest.TestCase):
    def test_same_keys(self):
        en = set(load("en"))
        for lang in ("zh-Hans",):
            other = set(load(lang))
            self.assertEqual(sorted(en - other), [], "missing in " + lang)
            self.assertEqual(sorted(other - en), [], "extra in " + lang)

    def test_codes_have_labels(self):
        en = load("en")
        need = ["q." + q for qs in qn.QUESTIONS.values() for q in qs]
        need += ["section." + s for s, _, _ in qn.SECTIONS]
        need += ["position." + p[0] for p in qn.POSITIONS]
        need += ["reviewer." + r for r in qn.REVIEWER_TYPES]
        need += ["comp." + d for d in qn.STRENGTH_OPTIONS]
        need += ["dim." + d for d in qn.ARCHIVED_STRENGTH_OPTIONS]
        need += ["dim." + d for d, _ in scoring.CULTURE_DIMENSIONS]
        need += ["box." + b for b in scoring.NINE_BOX.values()]
        need += ["rating." + c for c, _ in qn.RATING_SCALE]
        need += ["prole." + r for r in qn.PIPELINE_ROLES]
        need += ["readiness." + r for r in qn.READINESS]
        need += ["role." + r for r in qn.ROLES]
        self.assertEqual([k for k in need if k not in en], [])


if __name__ == "__main__":
    unittest.main()
