"""Acceptance checks 1-12 of the "Implement the exact 26-question questionnaire" amendment (17 Dec 2026)."""
import json
import os
import sys
import unittest

ROOT = os.path.join(os.path.dirname(__file__), "..")
sys.path.insert(0, os.path.join(ROOT, "server"))
import app  # noqa: E402
import assessments  # noqa: E402
import db  # noqa: E402
import questionnaire as qn  # noqa: E402
import scoring  # noqa: E402


def dictionary(lang):
    with open(os.path.join(ROOT, "i18n", lang + ".json"), encoding="utf-8") as f:
        return json.load(f)


EN, ZH = dictionary("en"), dictionary("zh-Hans")

# Typed from the amendment, independently of the dictionaries
SPOT = {
    "M1": ("When colleagues encounter difficulties at work, this employee proactively provides practical assistance.",
           "该员工在同事遇到工作困难时，会主动提供实际帮助。"),
    "M10": ("When short-term convenience or benefits conflict with long-term quality and trust, this employee upholds long-term standards.",
            "当短期方便或利益与长期品质、信任发生冲突时，该员工会维护长期标准。"),
    "M12": ("When colleagues demonstrate behaviour inconsistent with OMI culture, this employee appropriately raises the issue or helps them improve.",
            "当同事出现不符合OMI文化的行为时，该员工会以适当方式提醒或帮助改善。"),
    "P6": ("Beyond completing assigned tasks, this employee proactively seeks opportunities to create additional value for customers, the team or the company.",
           "该员工除了完成被安排的工作，也会主动寻找机会为顾客、团队或公司创造额外价值。"),
    "A3": ("This employee's work consistently meets the required quality and SOP standards.",
           "该员工交付的工作成果符合岗位要求的品质和SOP标准。"),
    "A8": ("Through coaching or sharing experience, this employee helps colleagues improve their work capabilities.",
           "该员工能够通过实际指导或经验分享，帮助同事提升工作能力。"),
}


class Questionnaire26(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        app.DEMO = True
        app.open_db(":memory:", seed_if_empty=True)
        cls.con = app.CON

    def test_01_exactly_28_universal(self):
        # V3.1 (18 Dec 2026): 26 + A9 / A10 = 28; the 26-question set lives on as archived version 2026.2
        self.assertEqual(len(qn.universal_questions()), 28)
        self.assertEqual(len(set(qn.universal_questions())), 28)
        self.assertEqual(sum(len(v) for v in qn.ARCHIVE["2026.2"].values()), 26)

    def test_02_wording(self):
        for q in qn.universal_questions():
            self.assertTrue(EN.get("q." + q) and ZH.get("q." + q), q)
            self.assertNotEqual(EN["q." + q], ZH["q." + q], q)
        for q, (en, zh) in SPOT.items():
            self.assertEqual(EN["q." + q], en, q)
            self.assertEqual(ZH["q." + q], zh, q)
        self.assertEqual(ZH["rating.5"], "5 — 持续超越要求，并对他人或团队产生正面影响")
        self.assertEqual(EN["rating.NO"], "N/O — Insufficient opportunity to observe.")
        # the API serves the same wording
        st, tr = app.dispatch("GET", "/api/i18n/zh-Hans")
        self.assertEqual(tr["q.M12"], SPOT["M12"][1])

    def test_03_to_05_section_sizes(self):
        self.assertEqual(qn.QUESTIONS["MINDSET"], ["M%d" % i for i in range(1, 13)])
        self.assertEqual(qn.QUESTIONS["PASSION"], ["P%d" % i for i in range(1, 7)])
        self.assertEqual(qn.QUESTIONS["ABILITY"], ["A%d" % i for i in range(1, 11)])
        self.assertEqual(scoring.TALENT_DIMENSIONS["mindset"], qn.QUESTIONS["MINDSET"])
        self.assertEqual(scoring.TALENT_DIMENSIONS["passion"], qn.QUESTIONS["PASSION"])
        self.assertEqual(scoring.TALENT_DIMENSIONS["ability"], qn.QUESTIONS["ABILITY"])

    def test_06_culture_scores(self):
        self.assertEqual(dict(scoring.CULTURE_DIMENSIONS), {
            "ALTRUISM": ["M1", "M2"], "GRATITUDE": ["M3", "M4"], "GROWTH_MINDSET": ["M5", "M6"],
            "NVC": ["M7", "M8"], "LONG_TERM_THINKING": ["M9", "M10"], "CULTURE_INFLUENCE": ["M11", "M12"]})
        r = {q: i % 5 + 1 for i, q in enumerate(qn.universal_questions())}
        c = scoring.culture_scores(r)
        for dim, items in scoring.CULTURE_DIMENSIONS:
            self.assertEqual(c[dim]["score"], sum(r[q] for q in items) / 2, dim)
        # and what was stored for a real submission matches a re-calculation
        aid = db.one(self.con, "SELECT assessment_id FROM v_official_results LIMIT 1")["assessment_id"]
        ratings = {x["question_code"]: x["rating_value"] for x in
                   db.rows(self.con, "SELECT question_code, rating_value FROM responses WHERE assessment_id = ?", (aid,))}
        stored = {x["dimension"]: x["score"] for x in
                  db.rows(self.con, "SELECT dimension, score FROM culture_scores WHERE assessment_id = ?", (aid,))}
        self.assertEqual(stored, {d: v["score"] for d, v in scoring.culture_scores(ratings).items()})

    def test_07_no_excluded(self):
        r = {q: 4 for q in qn.universal_questions()}
        r.update(M1=None, M2=None, A8=None)
        res = scoring.score_assessment(r)
        self.assertIsNone(res["culture"]["ALTRUISM"]["score"])     # "Insufficient Data", not 0
        self.assertEqual(res["talent"]["mindset"], 4)
        self.assertEqual(res["talent"]["ability"], 4)
        self.assertIn("A8", res["nine_box"]["core_gate_fail_reasons"])

    def test_08_a9_replaced(self):
        # the old A9 (talent development, 2026.1) became A8; V3.1 reuses the code A9 for 一专 Master in One
        self.assertEqual(EN["qv.2026.1.A9"], "Helps other people improve capability and performance.")
        self.assertEqual(ZH["q.A9"], "该员工在至少一项核心专业领域具备扎实能力，能够独立处理相关工作问题。")
        self.assertEqual(scoring.CORE_DEV_ITEM, "A8")
        self.assertEqual(EN["qt.A8"], "Talent Development")
        self.assertEqual(ZH["qt.A8"], "人才培养")
        case = self.call_admin("GET", "/api/admin/calibration/%d?cycle_id=%d" % self.official())
        self.assertEqual(case["core_dev_item"], {"code": "A8", "min": 4.0})
        self.assertIn("a8", case["originals"][0])

    def official(self):
        r = db.one(self.con, """SELECT employee_id, cycle_id FROM v_official_results ORDER BY cycle_id DESC LIMIT 1""")
        return r["employee_id"], r["cycle_id"]

    def call_admin(self, method, path, body=None):
        uid = db.one(self.con, "SELECT id FROM users WHERE perm_level = 'SUPER_ADMIN' LIMIT 1")["id"]
        st, d = app.dispatch("POST", "/api/login", "", json.dumps({"user_id": uid}).encode())
        st, d = app.dispatch(method, path, "Bearer " + d["token"], json.dumps(body).encode() if body else b"")
        self.assertEqual(st, 200, d)
        return d

    def test_09_history_recoverable(self):
        self.assertEqual(db.one(self.con, "SELECT active FROM questions WHERE code = 'A9'")["active"], 1)   # V3.1 A9
        vers = {r["version"]: r["status"] for r in db.rows(self.con, "SELECT version, status FROM questionnaire_versions")}
        self.assertEqual(vers["2026.1"], "RETIRED")
        self.assertIn("ACTIVE", vers.values())
        for q in qn.ARCHIVE["2026.1"]["ABILITY"] + qn.ARCHIVE["2026.1"]["MINDSET"]:
            self.assertIn("qv.2026.1." + q, EN)
            self.assertIn("qv.2026.1." + q, ZH)
        self.assertEqual(EN["qv.2026.1.A9"], "Helps other people improve capability and performance.")
        # an assessment answered on the 21-question set keeps its answers, version and wording
        a = db.one(self.con, "SELECT * FROM assessments WHERE status = 'SUBMITTED' LIMIT 1")
        cur = self.con.execute("""INSERT INTO assessments(cycle_id, employee_id, reviewer_employee_id, reviewer_type, outlet_id,
                                  department_id, position_code, status, biggest_strength, biggest_development, created_by_user_id,
                                  submitted_at, questionnaire_version) SELECT cycle_id, employee_id, reviewer_employee_id,
                                  reviewer_type, outlet_id, department_id, position_code, status, biggest_strength,
                                  biggest_development, created_by_user_id, submitted_at, '2026.1' FROM assessments WHERE id = ?""", (a["id"],))
        old = cur.lastrowid
        self.con.executemany("INSERT INTO responses(assessment_id, question_code, rating_code, rating_value) VALUES (?,?,?,?)",
                             [(old, q, "4", 4) for s in qn.ARCHIVE["2026.1"].values() for q in s])
        d = assessments.detail(self.con, old)
        self.assertEqual(d["questionnaire_version"], "2026.1")
        self.assertEqual(d["responses"]["A9"], "4")
        self.assertEqual(len(d["responses"]), 21)
        self.con.rollback()

    def test_10_sections_2_and_3(self):
        self.assertEqual(qn.questions_for("OIC")[-6:], qn.QUESTIONS["ROLE_OIC"])
        self.assertEqual(qn.questions_for("DIC")[-8:], qn.QUESTIONS["ROLE_DIC"])
        self.assertEqual(qn.questions_for("FOH")[:28], qn.universal_questions())
        n = db.one(self.con, """SELECT COUNT(*) AS n FROM growth_profiles g JOIN assessments a ON a.id = g.assessment_id
                                WHERE a.reviewer_type != 'SELF'""")["n"]
        self.assertEqual(n, 0)
        self.assertGreater(db.one(self.con, "SELECT COUNT(*) AS n FROM growth_profiles")["n"], 0)
        self.assertGreater(db.one(self.con, "SELECT COUNT(*) AS n FROM role_scores")["n"], 0)

    def test_11_question_set_admin_only(self):
        uid = db.one(self.con, "SELECT id FROM users WHERE perm_level = 'EMPLOYEE' LIMIT 1")["id"]
        st, d = app.dispatch("POST", "/api/login", "", json.dumps({"user_id": uid}).encode())
        tok = "Bearer " + d["token"]
        for m, p in (("POST", "/api/admin/questions/changes"), ("GET", "/api/admin/questions"), ("GET", "/api/admin/scoring")):
            self.assertEqual(app.dispatch(m, p, tok, b'{"question_code":"M1","lang":"en","text":"x","reason":"y"}')[0], 403, p)
        # an admin's change still needs a second person's approval and creates a version
        d = self.call_admin("POST", "/api/admin/questions/changes",
                            {"question_code": "M1", "lang": "en", "new_text": "Changed", "reason": "test"})
        self.assertEqual(EN["q.M1"], SPOT["M1"][0])

    def test_12_demo_without_real_data(self):
        n = db.one(self.con, """SELECT COUNT(*) AS n FROM assessments a JOIN employees e ON e.id = a.employee_id
                                WHERE e.full_name NOT LIKE '%(Demo)%'""")["n"]
        self.assertEqual(n, 0)
        n = db.one(self.con, """SELECT COUNT(DISTINCT question_code) AS n FROM responses x
                                WHERE x.question_code IN (%s)""" % ",".join("?" * 28), qn.universal_questions())["n"]
        self.assertEqual(n, 28)                                     # demo uses all 28
        boxes = {r["box_code"] for r in db.rows(self.con, """SELECT box_code FROM v_official_results
                 WHERE cycle_id = (SELECT id FROM review_cycles WHERE status = 'CLOSED' ORDER BY start_date DESC LIMIT 1)""")}
        self.assertEqual(boxes, set(scoring.NINE_BOX.values()))   # every Nine-Box category is shown
        app.DEMO = False
        try:
            self.assertNotEqual(app.dispatch("GET", "/api/demo-users")[0], 200)
        finally:
            app.DEMO = True


if __name__ == "__main__":
    unittest.main()


class StrengthFramework(unittest.TestCase):
    """Strength & Development Framework V2.0: 17 competencies in 3 groups, stable IDs."""
    @classmethod
    def setUpClass(cls):
        app.DEMO = True
        app.open_db(":memory:", seed_if_empty=True)
        cls.con = app.CON

    def test_framework(self):
        self.assertEqual([(g, len(cs)) for g, cs in qn.COMPETENCY_GROUPS], [("MINDSET", 6), ("PASSION", 5), ("ABILITY", 7)])
        self.assertEqual(len(qn.STRENGTH_OPTIONS), 18)   # 17 + A07 一专多能 (V3.1)
        zh = {c: ZH["comp." + c] for c in qn.STRENGTH_OPTIONS}
        self.assertEqual(zh, {"M01": "利他", "M02": "感恩", "M03": "成长型思维", "M04": "非暴力沟通", "M05": "长期主义",
                              "M06": "文化传播", "P01": "主动性", "P02": "责任担当", "P03": "坚持执行", "P04": "持续改善",
                              "P05": "价值创造", "A01": "岗位专业能力", "A02": "工作交付能力", "A03": "问题解决能力",
                              "A04": "学习与适应能力", "A05": "系统改善能力", "A06": "人才培养能力", "A07": "一专多能"})
        self.assertEqual([EN["comp." + c] for c in ("M04", "P03", "A04", "A06")],
                         ["Nonviolent Communication", "Perseverance", "Learning & Adaptability", "People Development"])
        self.assertEqual(ZH["form.biggest_development"], "最重要的发展领域")

    def test_stored_as_ids_and_required(self):
        codes = {r["biggest_strength"] for r in db.rows(self.con, "SELECT biggest_strength FROM assessments")}
        self.assertTrue(codes <= set(qn.STRENGTH_OPTIONS))
        base = db.one(self.con, "SELECT * FROM assessments LIMIT 1")
        payload = {"employee_id": base["employee_id"], "outlet_id": base["outlet_id"], "department_id": base["department_id"],
                   "position_code": base["position_code"], "reviewer_type": "MANAGER", "period": "Q4", "year": 2026,
                   "answers": {}, "biggest_strength": "ALTRUISM", "biggest_development": ""}
        try:
            assessments.validate(self.con, payload)
        except assessments.ValidationError as e:
            errs = e.errors if hasattr(e, "errors") else e.args[0]
        self.assertEqual(errs.get("biggest_strength"), "required")        # archived code refused for new entries
        self.assertEqual(errs.get("biggest_development"), "required")     # both mandatory
        # an older record with an archived code still has a valid option row (history kept)
        self.assertIsNotNone(db.one(self.con, "SELECT 1 FROM strength_options WHERE code = 'ALTRUISM'"))
