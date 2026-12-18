"""V3.0 acceptance tests 1–16, run through the real API (app.dispatch) with one account per permission level."""
import base64
import io
import json
import os
import re
import sys
import unittest
import zipfile

ROOT = os.path.join(os.path.dirname(__file__), "..")
sys.path.insert(0, os.path.join(ROOT, "server"))
import app  # noqa: E402
import db  # noqa: E402
import growth  # noqa: E402
import questionnaire as qn  # noqa: E402
import scoring  # noqa: E402

ADMIN_GETS = ["/api/admin/overview", "/api/admin/employees", "/api/admin/users", "/api/admin/cycles",
              "/api/admin/questions", "/api/admin/scoring", "/api/admin/ninebox", "/api/admin/360",
              "/api/admin/culture?by=outlet", "/api/admin/development", "/api/admin/audit",
              "/api/admin/export/dimensions?format=csv", "/api/admin/calibration/1", "/api/happiness/heatmap"]


def full_growth():
    return {"wealth": {w: {"satisfaction": "4", "progress": "NO_CHANGE", "priority": "MEDIUM"} for w in growth.WEALTH},
            "core_skill": "OPERATIONS", "current_level": "GROWTH_MINDSET", "target_level": "VALUE_CREATOR",
            "skills": ["LEADERSHIP"], "priority_wealth": "TIME", "priority_skill": "LEADERSHIP"}


class V3(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        app.DEMO = True
        app.open_db(":memory:", seed_if_empty=True)
        cls.con = app.CON
        cls.uid = {r["full_name"]: r["id"] for r in db.rows(cls.con, """SELECT u.id, e.full_name FROM users u
                                                                       JOIN employees e ON e.id = u.employee_id""")}
        cls.eid = {r["full_name"]: r["id"] for r in db.rows(cls.con, "SELECT id, full_name FROM employees")}
        lv = lambda level: db.one(cls.con, """SELECT e.full_name FROM users u JOIN employees e ON e.id = u.employee_id
                                              WHERE u.perm_level = ? ORDER BY e.id LIMIT 1""", (level,))["full_name"]
        cls.acct = {L: lv(L) for L in ("SUPER_ADMIN", "HQ_ADMIN", "CEO", "COO", "CMO", "DIC", "AREA_MANAGER", "OIC", "EMPLOYEE")}
        cls.tok = {}

    # ------------------------------------------------------------ helpers
    def call(self, who, method, path, body=None):
        if who not in self.tok:
            st, d = app.dispatch("POST", "/api/login", "", json.dumps({"user_id": self.uid[who]}).encode())
            self.assertEqual(st, 200, d)
            self.tok[who] = d["token"]
        return app.dispatch(method, path, "Bearer " + self.tok[who], json.dumps(body).encode() if body is not None else b"")

    def ok(self, who, method, path, body=None):
        st, d = self.call(who, method, path, body)
        self.assertEqual(st, 200, (who, path, d))
        return d

    def pending(self, who, kind=None):
        tasks = self.ok(who, "GET", "/api/my/tasks")["pending"]
        return [t for t in tasks if kind is None or t["reviewer_type"] == kind]

    def answer(self, task, value="4", **extra):
        codes = [q for s in task["sections"] for q in s["questions"]]
        body = {"answers": {q: value for q in codes}, "biggest_strength": qn.STRENGTH_OPTIONS[0],
                "biggest_development": qn.STRENGTH_OPTIONS[1]}
        if task["growth"]:
            body["growth"] = full_growth()
        body.update(extra)
        return body

    # ------------------------------------------------------------ 0. one account per level
    def test_00_one_account_per_level(self):
        for level, name in self.acct.items():
            me = self.ok(name, "GET", "/api/me")
            self.assertEqual(me["perm_level"], level)
            self.assertEqual(me["is_admin"], level in ("SUPER_ADMIN", "HQ_ADMIN", "CEO", "COO"), level)

    # ------------------------------------------------------------ 1. admin sees org-wide data
    def test_01_admin_org_wide(self):
        active = db.one(self.con, "SELECT COUNT(*) AS n FROM employees WHERE status = 'ACTIVE'")["n"]
        for level in ("SUPER_ADMIN", "HQ_ADMIN", "CEO", "COO"):
            d = self.ok(self.acct[level], "GET", "/api/admin/overview")
            self.assertEqual(d["total_employees"], active, level)
            self.assertEqual(len(self.ok(self.acct[level], "GET", "/api/admin/employees?status=ACTIVE")), active)

    # ------------------------------------------------------------ 2. non-admins blocked from admin pages and APIs
    def test_02_non_admin_blocked(self):
        for level in ("CMO", "DIC", "AREA_MANAGER", "OIC", "EMPLOYEE"):
            for p in ADMIN_GETS:
                st, _ = self.call(self.acct[level], "GET", p)
                self.assertEqual(st, 403, (level, p))
            st, _ = self.call(self.acct[level], "PUT", "/api/admin/users/%d" % self.uid[self.acct[level]],
                              {"level": "SUPER_ADMIN", "reason": "x"})
            self.assertEqual(st, 403)
        # HQ Admin cannot manage permissions; COO neither by default (configurable per person)
        self.assertEqual(self.call(self.acct["HQ_ADMIN"], "GET", "/api/admin/users")[0], 403)

    # ------------------------------------------------------------ 3. managers evaluate only authorised staff
    def test_03_manager_scope(self):
        oic = self.acct["OIC"]
        me = self.eid[oic]
        reports = {r["id"] for r in db.rows(self.con, "SELECT id FROM employees WHERE manager_id = ?", (me,))}
        for t in self.ok(oic, "GET", "/api/my/tasks")["pending"]:
            if t["reviewer_type"] == "MANAGER":
                self.assertIn(t["employee_id"], reports)
        other = db.one(self.con, "SELECT id FROM reviewers WHERE reviewer_employee_id != ? AND status = 'PENDING' LIMIT 1", (me,))
        self.assertEqual(self.call(oic, "GET", "/api/my/tasks/%d" % other["id"])[0], 404)
        self.assertEqual(self.call(oic, "POST", "/api/my/tasks/%d/submit" % other["id"], {})[0], 404)
        # HR cannot assign a MANAGER review to someone who is not that person's manager
        cyc = db.one(self.con, "SELECT id FROM review_cycles WHERE status = 'OPEN'")["id"]
        stranger = db.one(self.con, "SELECT id FROM employees WHERE manager_id IS NOT NULL AND manager_id != ? LIMIT 1", (me,))
        st, d = self.call(self.acct["HQ_ADMIN"], "POST", "/api/admin/cycles/%d/assignments" % cyc,
                          {"employee_id": stranger["id"], "reviewer_employee_id": me, "reviewer_type": "MANAGER"})
        self.assertEqual(st, 400, d)

    # ------------------------------------------------------------ 4 + 6. employee completes own (Self includes 3.0)
    def test_04_employee_self_assessment(self):
        emp = self.acct["EMPLOYEE"]
        task = self.ok(emp, "GET", "/api/my/tasks/%d" % self.pending(emp, "SELF")[0]["id"])
        self.assertTrue(task["growth"])                              # 6. Self includes 3.0
        self.assertNotIn("nine_box", json.dumps(task))               # no live classification
        body = self.answer(task)
        self.ok(emp, "PUT", "/api/my/tasks/%d/draft" % task["id"], {"answers": {"M1": "4"}})
        self.assertEqual(self.ok(emp, "GET", "/api/my/tasks/%d" % task["id"])["draft"]["answers"], {"M1": "4"})
        self.assertEqual(self.call(emp, "POST", "/api/my/tasks/%d/submit" % task["id"],
                                   dict(body, growth={"core_skill": "NOPE"}))[0], 400)   # 3.0 answers must be valid (but are voluntary)
        aid = self.ok(emp, "POST", "/api/my/tasks/%d/submit" % task["id"], body)["id"]
        self.assertIsNotNone(db.one(self.con, "SELECT 1 FROM growth_profiles WHERE assessment_id = ?", (aid,)))
        self.assertEqual(self.call(emp, "POST", "/api/my/tasks/%d/submit" % task["id"], body)[0], 409)   # read-only
        self.assertEqual(self.call(emp, "PUT", "/api/my/tasks/%d/draft" % task["id"], body)[0], 409)

    def test_04b_evidence_optional_everywhere(self):
        mgr = db.one(self.con, """SELECT e.full_name FROM reviewers r JOIN employees e ON e.id = r.reviewer_employee_id
                                   WHERE r.reviewer_type = 'MANAGER' AND r.status = 'PENDING' GROUP BY e.id
                                   HAVING COUNT(*) >= 2 ORDER BY e.id LIMIT 1""")["full_name"]
        tasks = self.pending(mgr, "MANAGER")
        task = self.ok(mgr, "GET", "/api/my/tasks/%d" % tasks[0]["id"])
        self.assertIn("COMMUNICATION", [s["code"] for s in task["sections"] if s["layer"] == "1.0"])
        body = self.answer(task, "5")                               # 5s with no evidence: accepted
        aid = self.ok(mgr, "POST", "/api/my/tasks/%d/submit" % task["id"], body)["id"]
        self.assertEqual(db.one(self.con, "SELECT COUNT(*) AS n FROM responses WHERE assessment_id = ? AND evidence_type IS NOT NULL",
                                (aid,))["n"], 0)
        task = self.ok(mgr, "GET", "/api/my/tasks/%d" % tasks[1]["id"])
        body = self.answer(task, "3")                               # evidence on a 3, and a note with no type
        body["evidence"] = {"M1": {"type": "KPI_RECORD", "note": "Monthly KPI sheet"}, "A2": {"note": "Rostered 6 days"},
                            "P1": {"type": "NOT_A_TYPE"}}
        st, d = self.call(mgr, "POST", "/api/my/tasks/%d/submit" % task["id"], body)
        self.assertEqual((st, d["errors"]), (400, {"ev.P1": "invalid"}))
        del body["evidence"]["P1"]
        aid = self.ok(mgr, "POST", "/api/my/tasks/%d/submit" % task["id"], body)["id"]
        a = self.ok(self.acct["SUPER_ADMIN"], "GET", "/api/assessments/%d" % aid)
        none = {"level": None, "action": None, "outcome": None}
        self.assertEqual(a["evidence"]["M1"], dict(none, type="KPI_RECORD", note="Monthly KPI sheet"))
        self.assertEqual(a["evidence"]["A2"], dict(none, type=None, note="Rostered 6 days"))
        self.assertEqual(a["communication"]["score"], 3.0)
        self.assertFalse(a["communication"]["risk"])
        self.assertEqual(db.one(self.con, "SELECT questionnaire_version AS v FROM assessments WHERE id = ?", (aid,))["v"],
                         db.current_version(self.con))

    # ------------------------------------------------------------ 5. OIC and Area Manager questions in the right cases
    def test_05_role_questions(self):
        cases = {"OIC": "ROLE_OIC", "AREA_MANAGER": "ROLE_AREA_MANAGER", "FOH": None, "SUPERVISOR": None}
        for pos, sec in cases.items():
            r = db.one(self.con, """SELECT r.id, r.reviewer_employee_id FROM reviewers r JOIN employees e ON e.id = r.employee_id
                                    WHERE e.position_code = ? AND r.reviewer_type = 'SELF' AND r.status = 'PENDING' LIMIT 1""", (pos,))
            if not r:
                r = db.one(self.con, """SELECT r.id, r.reviewer_employee_id FROM reviewers r JOIN employees e ON e.id = r.employee_id
                                        WHERE e.position_code = ? AND r.reviewer_type = 'SELF' LIMIT 1""", (pos,))
            who = db.one(self.con, "SELECT full_name FROM employees WHERE id = ?", (r["reviewer_employee_id"],))["full_name"]
            task = self.ok(who, "GET", "/api/my/tasks/%d" % r["id"])
            role = [s["code"] for s in task["sections"] if s["layer"] == "2.0"]
            self.assertEqual(role, [sec] if sec else [], pos)
            self.assertEqual(len([s for s in task["sections"] if s["layer"] == "1.0"]), 4)   # 1.1-1.3 + 1.4 Communication

    # ------------------------------------------------------------ 7. peer and direct-report reviews have no 3.0
    def test_07_no_growth_for_others(self):
        r = db.one(self.con, """SELECT r.id, e.full_name FROM reviewers r JOIN employees e ON e.id = r.reviewer_employee_id
                                WHERE r.reviewer_type = 'PEER' AND r.status = 'PENDING' LIMIT 1""")
        task = self.ok(r["full_name"], "GET", "/api/my/tasks/%d" % r["id"])
        self.assertFalse(task["growth"])
        body = self.answer(task, "4", growth=full_growth())          # extra 3.0 data is dropped, never stored
        aid = self.ok(r["full_name"], "POST", "/api/my/tasks/%d/submit" % r["id"], body)["id"]
        self.assertIsNone(db.one(self.con, "SELECT 1 FROM growth_profiles WHERE assessment_id = ?", (aid,)))
        self.assertIsNone(db.one(self.con, "SELECT 1 FROM wealth_responses WHERE assessment_id = ?", (aid,)))

    # ------------------------------------------------------------ 8. 360 shows sources separately
    def test_08_360_separate(self):
        d = self.ok(self.acct["SUPER_ADMIN"], "GET", "/api/admin/360?cycle_id=%d" % self.closed_cycle())
        multi = [p for p in d["people"] if len(p["groups"]) >= 3]
        self.assertTrue(multi)
        for p in multi:
            for g, v in p["groups"].items():
                self.assertIn(g, qn.REVIEWER_TYPES)
                self.assertGreaterEqual(v["n"], 1)
            self.assertNotIn("overall", p)
            self.assertNotIn("average", p)

    def closed_cycle(self):
        return db.one(self.con, "SELECT id FROM review_cycles WHERE status = 'CLOSED' ORDER BY start_date DESC LIMIT 1")["id"]

    # ------------------------------------------------------------ 9 + 10. Nine-Box correct, N/O is not zero
    def test_09_nine_box_matches_engine(self):
        for r in db.rows(self.con, "SELECT assessment_id, box_code FROM v_official_results LIMIT 40"):
            ratings = {x["question_code"]: x["rating_value"] for x in
                       db.rows(self.con, "SELECT question_code, rating_value FROM responses WHERE assessment_id = ?", (r["assessment_id"],))}
            self.assertEqual(scoring.score_assessment(ratings)["nine_box"]["box"], r["box_code"])

    def test_10_no_is_not_zero(self):
        ratings = {q: 4 for q in qn.universal_questions()}
        ratings["M1"] = None
        self.assertEqual(scoring.score_assessment(ratings)["talent"]["mindset"], 4.0)

    # ------------------------------------------------------------ 11. history stays intact (reopen + resubmit, employee changes)
    def test_11_history(self):
        emp = self.acct["EMPLOYEE"]
        done = [t for t in self.ok(emp, "GET", "/api/my/tasks")["completed"] if t["cycle_status"] == "OPEN"]
        if not done:
            self.test_04_employee_self_assessment()
            done = [t for t in self.ok(emp, "GET", "/api/my/tasks")["completed"] if t["cycle_status"] == "OPEN"]
        t = done[0]
        hr = self.acct["HQ_ADMIN"]
        self.assertEqual(self.call(hr, "POST", "/api/admin/assignments/%d/reopen" % t["id"], {"reason": ""})[0], 400)
        self.ok(hr, "POST", "/api/admin/assignments/%d/reopen" % t["id"], {"reason": "Wrong outlet selected"})
        task = self.ok(emp, "GET", "/api/my/tasks/%d" % t["id"])
        self.assertEqual(task["reopen_reason"], "Wrong outlet selected")
        new = self.ok(emp, "POST", "/api/my/tasks/%d/submit" % t["id"], self.answer(task, "3"))["id"]
        old = db.one(self.con, "SELECT * FROM assessments WHERE id = ?", (t["assessment_id"],))
        self.assertEqual(old["superseded_by"], new)                  # kept, marked as replaced
        self.assertIsNotNone(db.one(self.con, "SELECT 1 FROM assessment_history WHERE assessment_id = ? AND action = 'REOPENED'", (old["id"],)))
        acts = {r["action"] for r in db.rows(self.con, "SELECT action FROM audit_log")}
        self.assertTrue({"ASSESSMENT_SUBMITTED", "ASSESSMENT_REOPENED"} <= acts)
        # employee record change keeps the old value
        e = self.eid[emp]
        self.ok(hr, "PUT", "/api/admin/employees/%d" % e, {"hire_date": "2020-02-02", "reason": "HR file"})
        h = db.one(self.con, "SELECT * FROM employee_history WHERE employee_id = ? AND field = 'hire_date'", (e,))
        self.assertEqual(h["new_value"], "2020-02-02")
        # closed cycles cannot be reopened assignment by assignment
        closed = db.one(self.con, "SELECT id FROM reviewers WHERE cycle_id = ? AND status = 'COMPLETED' LIMIT 1", (self.closed_cycle(),))
        self.assertEqual(self.call(hr, "POST", "/api/admin/assignments/%d/reopen" % closed["id"], {"reason": "x"})[0], 409)

    # ------------------------------------------------------------ 12. no URL tampering
    def test_12_no_tampering(self):
        emp = self.acct["EMPLOYEE"]
        me = self.eid[emp]
        other = db.one(self.con, "SELECT id FROM employees WHERE id != ? AND manager_id IS NOT NULL LIMIT 1", (me,))["id"]
        self.assertEqual(self.call(emp, "GET", "/api/employees/%d" % other)[0], 403)
        self.assertEqual(self.call(emp, "GET", "/api/employees/%d/360" % other)[0], 403)
        a = db.one(self.con, "SELECT id FROM assessments WHERE employee_id != ? AND reviewer_employee_id != ? LIMIT 1", (me, me))
        self.assertEqual(self.call(emp, "GET", "/api/assessments/%d" % a["id"])[0], 403)
        # feedback about me in the open (unreleased) cycle stays hidden until release
        cyc = db.one(self.con, "SELECT id FROM review_cycles WHERE status = 'OPEN'")["id"]
        b = db.one(self.con, "SELECT id FROM assessments WHERE employee_id = ? AND reviewer_employee_id != ? AND cycle_id = ?",
                   (me, me, cyc))
        if b:
            self.assertEqual(self.call(emp, "GET", "/api/assessments/%d" % b["id"])[0], 403)
        self.assertEqual(self.call(emp, "POST", "/api/assessments", {})[0], 404)   # no free-form creation
        self.assertEqual(self.call(emp, "POST", "/api/assessments/preview", {})[0], 404)   # no live preview

    # ------------------------------------------------------------ 13. language switching in every module
    def test_13_languages(self):
        with open(os.path.join(ROOT, "i18n", "en.json"), encoding="utf-8") as f:
            en = json.load(f)
        with open(os.path.join(ROOT, "i18n", "zh-Hans.json"), encoding="utf-8") as f:
            zh = json.load(f)
        self.assertEqual(set(en) - set(zh), set())
        used = set()
        for d, _, files in os.walk(os.path.join(ROOT, "web", "js")):
            for f in files:
                with open(os.path.join(d, f), encoding="utf-8") as fh:
                    used |= set(re.findall(r'\bt\("([a-zA-Z0-9_.]+)"', fh.read()))
        missing = sorted(k for k in used if not k.endswith(".") and k not in en)
        self.assertEqual(missing, [])
        self.assertEqual(db.LANGS, ["en", "zh-Hans"])
        for lang in db.LANGS:
            self.assertEqual(app.dispatch("GET", "/api/i18n/" + lang)[0], 200)
        self.assertEqual(app.dispatch("GET", "/api/i18n/zh-Hant")[0], 404)

    # ------------------------------------------------------------ 14. exports respect permissions
    def test_14_exports(self):
        for level in ("CMO", "DIC", "AREA_MANAGER", "OIC", "EMPLOYEE"):
            self.assertEqual(self.call(self.acct[level], "GET", "/api/admin/export/dimensions?format=csv")[0], 403)
        cyc = self.closed_cycle()
        full = self.ok(self.acct["HQ_ADMIN"], "GET", "/api/admin/export/dimensions?format=xlsx&cycle_id=%d" % cyc)
        z = zipfile.ZipFile(io.BytesIO(base64.b64decode(full["data_b64"])))
        self.assertIn("xl/worksheets/sheet1.xml", z.namelist())
        n_all = db.one(self.con, "SELECT COUNT(*) AS n FROM v_official_results WHERE cycle_id = ?", (cyc,))["n"]
        self.assertEqual(full["rows"], n_all)
        # an Area Manager given EXPORT (and admin portal) still exports only their own area
        am = self.acct["AREA_MANAGER"]
        self.ok(self.acct["SUPER_ADMIN"], "PUT", "/api/admin/users/%d" % self.uid[am],
                {"caps": {"EXPORT": True, "ADMIN_PORTAL": True}, "reason": "area report"})
        part = self.ok(am, "GET", "/api/admin/export/dimensions?format=csv&cycle_id=%d" % cyc)
        self.assertLess(part["rows"], n_all)
        self.assertGreater(part["rows"], 0)
        self.assertEqual(db.one(self.con, "SELECT COUNT(*) AS n FROM audit_log WHERE action = 'EXPORT'")["n"] >= 2, True)
        self.ok(self.acct["SUPER_ADMIN"], "PUT", "/api/admin/users/%d" % self.uid[am],
                {"caps": {"EXPORT": None, "ADMIN_PORTAL": None}, "reason": "test done"})

    # ------------------------------------------------------------ 15. happiness stays confidential
    def test_15_happiness(self):
        mgr = self.acct["OIC"]
        rep = db.one(self.con, "SELECT id FROM employees WHERE manager_id = ? LIMIT 1", (self.eid[mgr],))["id"]
        e = self.ok(mgr, "GET", "/api/employees/%d" % rep)
        self.assertIsNone(e["growth"])
        self.assertFalse(e["growth_visible"])
        s = db.one(self.con, "SELECT a.id FROM assessments a JOIN growth_profiles g ON g.assessment_id = a.id WHERE a.employee_id = ?", (rep,))
        if s:
            self.assertIsNone(self.ok(mgr, "GET", "/api/assessments/%d" % s["id"])["growth"])
        for lvl in ("SUPER_ADMIN", "CEO"):             # executives: aggregates only
            boss = self.acct[lvl]
            self.assertIsNone(self.ok(boss, "GET", "/api/employees/%d" % rep)["growth"])
            hm = self.ok(boss, "GET", "/api/happiness/heatmap?by=outlet")
            for g in hm["groups"]:
                if g["n"] < 5:
                    self.assertTrue(g.get("suppressed"))
                    self.assertTrue(all(v is None for v in g["satisfaction"].values()))
        self.assertEqual(self.call(mgr, "GET", "/api/happiness/heatmap")[0], 403)
        # the employee sees their own
        who = db.one(self.con, "SELECT e.full_name FROM employees e JOIN growth_profiles g JOIN assessments a ON a.id = g.assessment_id "
                               "AND a.employee_id = e.id LIMIT 1")["full_name"]
        self.assertIsNotNone(self.ok(who, "GET", "/api/employees/%d" % self.eid[who])["growth"])

    # ------------------------------------------------------------ 16. original, proposed and final kept apart
    def test_16_calibration_separate(self):
        cyc = self.closed_cycle()
        r = db.one(self.con, """SELECT f.employee_id, f.box_code, f.assessment_id, m.full_name AS mgr FROM v_official_results f
                                JOIN employees e ON e.id = f.employee_id JOIN employees m ON m.id = e.manager_id
                                WHERE f.cycle_id = ? AND f.box_code != 'CORE_TALENT' LIMIT 1""", (cyc,))
        self.ok(r["mgr"], "POST", "/api/calibration/propose", {"employee_id": r["employee_id"], "cycle_id": cyc,
                                                               "box_code": "MAIN_FORCE", "justification": "Strong peak season"})
        st, _ = self.call(r["mgr"], "POST", "/api/admin/calibration", {"employee_id": r["employee_id"], "cycle_id": cyc,
                                                                       "box_code": "CORE_TALENT", "justification": "x"})
        self.assertEqual(st, 403)                                   # managers cannot set final ratings
        self.ok(self.acct["CEO"], "POST", "/api/admin/calibration", {"employee_id": r["employee_id"], "cycle_id": cyc,
                                                                    "box_code": "CORE_TALENT", "justification": "Calibration panel 12 Dec"})
        nb = self.ok(self.acct["CEO"], "GET", "/api/admin/ninebox?cycle_id=%d" % cyc)
        p = next(x for x in nb["people"] if x["employee_id"] == r["employee_id"])
        self.assertEqual((p["system_box"], p["proposed_box"], p["final_box"]), (r["box_code"], "MAIN_FORCE", "CORE_TALENT"))
        self.assertEqual(db.one(self.con, "SELECT box_code FROM nine_box_results WHERE assessment_id = ?",
                                (r["assessment_id"],))["box_code"], r["box_code"])   # original untouched
        case = self.ok(self.acct["CEO"], "GET", "/api/admin/calibration/%d?cycle_id=%d" % (r["employee_id"], cyc))
        self.assertEqual([d["kind"] for d in case["decisions"]], ["MANAGER_PROPOSED", "FINAL"])
        self.assertTrue(case["confidence"]["provisional"])

    # ------------------------------------------------------------ permissions are configurable, never self-lockout
    def test_17_permissions(self):
        ven = self.acct["CEO"]
        self.assertEqual(self.call(ven, "PUT", "/api/admin/users/%d" % self.uid[ven],
                                   {"caps": {"MANAGE_PERMISSIONS": False}, "reason": "x"})[0], 409)
        self.assertEqual(self.call(ven, "PUT", "/api/admin/users/%d" % self.uid[self.acct["EMPLOYEE"]],
                                   {"level": "SUPER_ADMIN", "reason": "x"})[0], 403)    # only a Super Admin grants it
        cmo = self.acct["CMO"]
        self.ok(ven, "PUT", "/api/admin/users/%d" % self.uid[cmo], {"caps": {"ADMIN_PORTAL": True}, "reason": "CMO dashboards"})
        self.assertTrue(self.ok(cmo, "GET", "/api/me")["is_admin"])
        self.ok(ven, "PUT", "/api/admin/users/%d" % self.uid[cmo], {"caps": {"ADMIN_PORTAL": None}, "reason": "revert"})
        self.assertFalse(self.ok(cmo, "GET", "/api/me")["is_admin"])
        st, d = app.dispatch("POST", "/api/admin/employees", "Bearer " + self.tok[ven],
                             json.dumps({"employee_no": "N001", "full_name": "New Starter", "outlet_id": 1, "department_id": 1,
                                         "position_code": "FOH"}).encode())
        self.assertEqual(st, 200, d)
        self.assertEqual(db.one(self.con, "SELECT perm_level FROM users WHERE employee_id = ?", (d["id"],))["perm_level"], "EMPLOYEE")


if __name__ == "__main__":
    unittest.main()
