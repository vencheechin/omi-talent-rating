"""Amendment: 1.0 universal / 2.0 role effectiveness kept apart; seed holds only org-chart people."""
import os
import sys
import unittest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "server"))
import db  # noqa: E402
import orgchart  # noqa: E402
import questionnaire as qn  # noqa: E402
import scoring  # noqa: E402
import seed  # noqa: E402
import three_sixty  # noqa: E402


class Layers(unittest.TestCase):
    def test_everyone_gets_same_universal_questions(self):
        base = qn.universal_questions()
        self.assertEqual(len(base), 28)
        self.assertEqual([len(qn.QUESTIONS[s]) for s in qn.UNIVERSAL_SECTIONS], [12, 6, 10])
        for pos, *_ in qn.POSITIONS:
            self.assertEqual(qn.questions_for(pos)[:28], base)

    def test_role_sets(self):
        self.assertEqual(qn.role_set("OIC"), "OIC")
        self.assertEqual(qn.role_set("EXECUTIVE", "COO"), "COO")
        self.assertEqual(qn.role_set("EXECUTIVE", "CMO"), "CMO")
        self.assertIsNone(qn.role_set("FOH"))
        self.assertEqual(len(qn.questions_for("DIC")), 28 + 7 + 8)
        self.assertEqual(len(qn.questions_for("FOH")), 28 + 7)

    def test_communication_is_separate(self):
        base = {q: 4 for q in qn.universal_questions()}
        bad = dict(base, **{q: 1 for q in qn.QUESTIONS["COMMUNICATION"]})
        a, b = scoring.score_assessment(base), scoring.score_assessment(bad)
        self.assertEqual(a, b)                                     # talent, culture, risk and Nine Box unchanged
        c = scoring.communication(bad)
        self.assertEqual((c["score"], c["risk"], len(c["flagged"])), (1.0, True, 7))
        ok = scoring.communication(dict(base, C1=5, C2=4, C3=None, C4=3, C5=5, C6=4, C7=5))
        self.assertEqual((round(ok["score"], 2), ok["risk"], ok["items_rated"]), (4.33, False, 6))
        self.assertIsNone(scoring.communication(base))             # assessments from before 1.4

    def test_role_questions_do_not_change_talent(self):
        base = {q: 4 for q in qn.universal_questions()}
        low_role = dict(base, **{q: 1 for q in qn.QUESTIONS["ROLE_OIC"]})
        a, b = scoring.score_assessment(base), scoring.score_assessment(low_role)
        self.assertEqual(a["talent"], b["talent"])
        self.assertEqual(a["nine_box"], b["nine_box"])
        self.assertEqual(scoring.role_effectiveness(low_role, "OIC")["score"], 1)

    def test_pairwise_alignment(self):
        q = three_sixty.compare({"SELF": [5], "MANAGER": [3], "PEER": [5]})
        q.update({"code": "M1", "section": "MINDSET"})
        p = {(x["a"], x["b"]): x for x in three_sixty.pairwise([q])}
        self.assertEqual(p[("SELF", "MANAGER")]["score"], 50)
        self.assertEqual(p[("SELF", "PEER")]["band"], "HIGH")
        self.assertIsNone(p[("SELF", "DIRECT_REPORT")]["score"])
        g = three_sixty.group_gaps(q)
        self.assertEqual(g["blind_spot"], ["MANAGER"])

    def test_default_seed_has_only_org_chart_people(self):
        con = db.connect(":memory:")
        db.init_schema(con)
        seed.run(con, demo_staff=False)
        names = {r["full_name"] for r in db.rows(con, "SELECT full_name FROM employees")}
        chart = {p["name"] for p in orgchart.load_file()["people"]}
        self.assertEqual(names, chart)
        self.assertEqual(db.one(con, "SELECT COUNT(*) AS n FROM assessments")["n"], 0)

    def test_demo_names_are_tagged(self):
        con = db.connect(":memory:")
        db.init_schema(con)
        seed.run(con)
        chart = {p["name"] for p in orgchart.load_file()["people"]}
        others = [r["full_name"] for r in db.rows(con, "SELECT full_name FROM employees") if r["full_name"] not in chart]
        self.assertTrue(others and all(n.endswith(" (Demo)") for n in others))
        real = db.one(con, """SELECT COUNT(*) AS n FROM assessments a JOIN employees e ON e.id = a.employee_id
                              WHERE e.employee_no LIKE 'OMI%'""")["n"]
        self.assertEqual(real, 0)


if __name__ == "__main__":
    unittest.main()
