"""V3.1 (Three Happiness, Value Creation, 一专多能, voluntary 3.0) and V3.2 (Behaviour → Results → Sustainable Impact,
confidence, development verification, contribution dashboard) acceptance tests, through the real API."""
import json
import os
import sys
import unittest

ROOT = os.path.join(os.path.dirname(__file__), "..")
sys.path.insert(0, os.path.join(ROOT, "server"))
import app  # noqa: E402
import db  # noqa: E402
import growth  # noqa: E402
import orgchart  # noqa: E402
import questionnaire as qn  # noqa: E402
import scoring  # noqa: E402
import workflow  # noqa: E402

A9 = "该员工在至少一项核心专业领域具备扎实能力，能够独立处理相关工作问题。"
A10 = "该员工除了核心专业能力，还能有效运用其他相关技能完成不同类型的工作。"


class V31V32(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        app.DEMO = True
        app.open_db(":memory:", seed_if_empty=True)
        cls.con = app.CON
        cls.uid = {r["full_name"]: r["id"] for r in db.rows(cls.con, """SELECT u.id, e.full_name FROM users u
                                                                       JOIN employees e ON e.id = u.employee_id""")}
        cls.tok = {}
        lv = lambda level: db.one(cls.con, """SELECT e.full_name FROM users u JOIN employees e ON e.id = u.employee_id
                                              WHERE u.perm_level = ? ORDER BY e.id LIMIT 1""", (level,))["full_name"]
        cls.admin, cls.employee = lv("SUPER_ADMIN"), lv("EMPLOYEE")

    def call(self, who, method, path, body=None):
        if who not in self.tok:
            st, d = app.dispatch("POST", "/api/login", "", json.dumps({"user_id": self.uid[who]}).encode())
            self.tok[who] = d["token"]
        return app.dispatch(method, path, "Bearer " + self.tok[who], json.dumps(body).encode() if body is not None else b"")

    def ok(self, who, method, path, body=None):
        st, d = self.call(who, method, path, body)
        self.assertEqual(st, 200, (who, path, d))
        return d

    def manager_task(self):
        """A pending MANAGER review in the open cycle, with the reviewer's name."""
        r = db.one(self.con, """SELECT r.id, me.full_name FROM reviewers r JOIN review_cycles c ON c.id = r.cycle_id
                                JOIN employees me ON me.id = r.reviewer_employee_id JOIN users u ON u.employee_id = me.id
                                WHERE r.status = 'PENDING' AND c.status = 'OPEN' AND r.reviewer_type = 'MANAGER'
                                  AND EXISTS (SELECT 1 FROM development_plans p WHERE p.employee_id = r.employee_id
                                              AND p.approval = 'APPROVED' AND p.cycle_id != r.cycle_id)
                                ORDER BY r.id LIMIT 1""")
        return r["id"], r["full_name"]

    # ---------------------------------------------------------------- V3.1
    def test_01_three_happiness_15_components(self):
        th = self.ok(self.admin, "GET", "/api/meta")["growth"]["three_happiness"]
        self.assertEqual([g["code"] for g in th], ["PERSONAL", "CUSTOMER", "COMPANY"])
        self.assertEqual(sum(len(g["items"]) for g in th), 15)

    def test_02_a9_a10_wording_and_version(self):
        zh = json.load(open(os.path.join(ROOT, "i18n", "zh-Hans.json"), encoding="utf-8"))
        self.assertEqual(zh["q.A9"], A9)
        self.assertEqual(zh["q.A10"], A10)
        self.assertEqual(sum(len(v) for v in scoring.TALENT_DIMENSIONS.values()), 28)
        self.assertEqual(scoring.TALENT_DIMENSIONS["ability"], ["A%d" % i for i in range(1, 11)])
        self.assertEqual(sum(len(v) for v in qn.ARCHIVE["2026.2"].values()), 26)     # old history preserved
        v = {r["version"]: r["status"] for r in db.rows(self.con, "SELECT version, status FROM questionnaire_versions")}
        self.assertEqual(v["2026.3"], "ACTIVE")
        self.assertEqual(v["2026.2"], "RETIRED")
        old = db.one(self.con, """SELECT COUNT(*) AS n FROM responses r JOIN assessments a ON a.id = r.assessment_id
                                  WHERE a.questionnaire_version = '2026.2' AND r.question_code IN ('A9','A10')""")["n"]
        self.assertEqual(old, 0)                                                       # history not re-scored

    def test_03_master_many_and_value_creation_scores(self):
        ans = {c: 3 for c in scoring.TALENT_DIMENSIONS["ability"]}
        ans.update({"A9": 5, "A10": None, "P6": 4})
        s = scoring.talent_scores(ans)
        self.assertEqual(s["master_many"], 5.0)                                        # N/O excluded
        self.assertEqual(s["value_creation"], 4.0)
        self.assertNotIn("behaviour", s); self.assertNotIn("sustained", s)              # V3.2: no extra score

    def test_04_growth_is_voluntary_and_validated(self):
        self.assertEqual(growth.validate("SELF", {}), {})
        self.assertEqual(growth.validate("SELF", {"wealth": {"TIME": {"satisfaction": "9"}}}), {"g.TIME.satisfaction": "invalid"})
        g = {"wealth": {"TIME": {"satisfaction": 2, "target": 4}, "MONEY": {"satisfaction": 3}}}   # as loaded
        sm = growth.summary(g)
        self.assertEqual(sm["answered"], 2)
        self.assertEqual(sm["average"], 2.5)

    def test_05_manager_cannot_see_wealth(self):
        e = db.one(self.con, """SELECT a.employee_id, me.full_name FROM growth_profiles g JOIN assessments a ON a.id = g.assessment_id
                                JOIN employees x ON x.id = a.employee_id JOIN employees me ON me.id = x.manager_id
                                JOIN users u ON u.employee_id = me.id LIMIT 1""")
        if not e:
            self.skipTest("no growth data with a manager account")
        d = self.ok(e["full_name"], "GET", "/api/employees/%d" % e["employee_id"])
        self.assertIsNone(d["growth"])

    def test_06_role_focus(self):
        self.assertEqual(qn.role_focus("FOH", None), "FRONTLINE")
        self.assertEqual(qn.role_focus("OIC", None), "OIC")
        self.assertEqual(qn.role_focus("HQ_MANAGER", None), "HQ_DIC")
        tid, who = self.manager_task()
        self.assertIn("role_focus", self.ok(who, "GET", "/api/my/tasks/%d" % tid))

    # ---------------------------------------------------------------- V3.2
    def test_07_evidence_fields_stored(self):
        tid, who = self.manager_task()
        task = self.ok(who, "GET", "/api/my/tasks/%d" % tid)
        codes = [q for s in task["sections"] for q in s["questions"]]
        ev = {"A8": {"level": "SUSTAINED", "action": "DEVELOPING", "outcome": "INDEPENDENCE",
                     "type": "DIRECT_OBSERVATION", "note": "coached two new staff"}}
        bad = dict(ev, A7={"level": "HUGE"})
        body = {"answers": {q: "4" for q in codes}, "biggest_strength": "P05", "biggest_development": "A07",
                "value_outcome": "COSTS", "value_evidence": "Wastage log", "evidence": bad}
        if task.get("growth"):
            body["growth"] = {}
        self.assertEqual(self.call(who, "POST", "/api/my/tasks/%d/submit" % tid, body)[0], 400)
        body["evidence"] = ev
        aid = self.ok(who, "POST", "/api/my/tasks/%d/submit" % tid, body)["id"]
        r = db.one(self.con, "SELECT * FROM responses WHERE assessment_id = ? AND question_code = 'A8'", (aid,))
        self.assertEqual((r["evidence_level"], r["evidence_action"], r["evidence_outcome"]), ("SUSTAINED", "DEVELOPING", "INDEPENDENCE"))
        a = db.one(self.con, "SELECT * FROM assessments WHERE id = ?", (aid,))
        self.assertEqual((a["value_outcome"], a["questionnaire_version"]), ("COSTS", "2026.3"))
        # evidence never moves the score: the same answers without evidence give the same dimension scores
        t = db.one(self.con, "SELECT * FROM talent_scores WHERE assessment_id = ?", (aid,))
        self.assertEqual(t["ability"], 4.0)

    def test_08_confidence_levels_no_percentage(self):
        a = db.one(self.con, "SELECT employee_id, cycle_id FROM assessments WHERE reviewer_type = 'MANAGER' LIMIT 1")
        c = workflow.confidence(self.con, a["employee_id"], a["cycle_id"])
        self.assertIn(c["level"], ("HIGH", "MEDIUM", "LOW", "INSUFFICIENT"))
        self.assertNotIn("score", c)
        self.assertTrue(c["provisional"])
        nobody = db.one(self.con, """SELECT e.id FROM employees e WHERE NOT EXISTS
                                     (SELECT 1 FROM assessments a WHERE a.employee_id = e.id) LIMIT 1""")
        if nobody:
            self.assertEqual(workflow.confidence(self.con, nobody["id"], a["cycle_id"])["level"], "INSUFFICIENT")

    def test_09_verification_permission(self):
        p = db.one(self.con, """SELECT p.id, p.employee_id FROM development_plans p JOIN users u ON u.employee_id = p.employee_id
                                WHERE u.perm_level = 'EMPLOYEE' LIMIT 1""")
        # the employee themself may not verify their own plan
        me = db.one(self.con, "SELECT full_name FROM employees WHERE id = ?", (p["employee_id"],))["full_name"]
        self.assertEqual(self.call(me, "PUT", "/api/development/%d" % p["id"], {"verification": "ACHIEVED"})[0], 403)
        self.assertEqual(self.call(self.admin, "PUT", "/api/development/%d" % p["id"], {"verification": "MAYBE"})[0], 400)
        self.ok(self.admin, "PUT", "/api/development/%d" % p["id"], {"verification": "PARTIAL", "verification_note": "x"})
        self.assertEqual(db.one(self.con, "SELECT verification FROM development_plans WHERE id = ?", (p["id"],))["verification"], "PARTIAL")

    def test_10_plan_three_happiness_fields(self):
        mgr = db.one(self.con, """SELECT me.id, me.full_name FROM employees me JOIN users u ON u.employee_id = me.id
                                  WHERE u.perm_level = 'OIC' AND EXISTS (SELECT 1 FROM employees x WHERE x.manager_id = me.id) LIMIT 1""")
        rep = sorted(orgchart.direct_reports(self.con, mgr["id"]))[0]
        cyc = db.one(self.con, "SELECT id FROM review_cycles ORDER BY start_date DESC LIMIT 1")["id"]
        base = {"employee_id": rep, "cycle_id": cyc, "action": "Run the SOP refresher", "development_area": "A05"}
        bad = dict(base, contribution_area="COMPANY", contribution_component="SERVICE")   # SERVICE belongs to CUSTOMER
        self.assertEqual(self.call(mgr["full_name"], "POST", "/api/development", bad)[0], 400)
        pid = self.ok(mgr["full_name"], "POST", "/api/development",
                      dict(base, contribution_area="CUSTOMER", contribution_component="SERVICE", progress="FURTHER_IMPROVEMENT"))["id"]
        p = db.one(self.con, "SELECT * FROM development_plans WHERE id = ?", (pid,))
        self.assertEqual((p["contribution_area"], p["contribution_component"], p["progress"], p["approval"]),
                         ("CUSTOMER", "SERVICE", "FURTHER_IMPROVEMENT", "PROPOSED"))

    def test_11_contribution_dashboard_scope(self):
        d = self.ok(self.admin, "GET", "/api/dashboard/contribution?cycle_id=all")
        for k in ("coverage", "value_creation", "effectiveness", "confidence", "three_happiness", "master_many"):
            self.assertIn(k, d)
        self.assertNotEqual(self.call(self.employee, "GET", "/api/dashboard/contribution")[0], 200)
        self.assertNotIn("wealth", json.dumps(d).lower())                              # no personal wealth data

    def test_12_profile_contribution_section(self):
        e = db.one(self.con, "SELECT employee_id FROM assessments WHERE reviewer_type = 'MANAGER' LIMIT 1")["employee_id"]
        c = self.ok(self.admin, "GET", "/api/employees/%d" % e)["contribution"]
        for k in ("talent", "capability", "evidence", "plans"):
            self.assertIn(k, c)
        for ev in c["evidence"]:
            self.assertNotIn("reviewer_name", ev)                                      # evidence shown without names

    def test_13_languages(self):
        self.assertEqual(sorted(f for f in os.listdir(os.path.join(ROOT, "i18n")) if f.endswith(".json")), ["en.json", "zh-Hans.json"])
        en = json.load(open(os.path.join(ROOT, "i18n", "en.json"), encoding="utf-8"))
        zh = json.load(open(os.path.join(ROOT, "i18n", "zh-Hans.json"), encoding="utf-8"))
        for k in ("nb.danger", "evlevel.SUSTAINED", "v3.conf.INSUFFICIENT", "verify.SUSTAINED", "cg.coverage", "happy.CUSTOMER.SERVICE"):
            self.assertIn(k, en); self.assertIn(k, zh)

    def test_14_real_people_have_no_demo_ratings(self):
        n = db.one(self.con, """SELECT COUNT(*) AS n FROM assessments a JOIN employees e ON e.id = a.employee_id
                                WHERE e.full_name NOT LIKE '%(Demo)%'""")["n"]
        self.assertEqual(n, 0)


if __name__ == "__main__":
    unittest.main()
