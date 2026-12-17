"""Org Chart module: import from org/org_chart.json, structure helpers, and that real HQ staff
get no generated demo ratings. Also the admin anonymity setting."""
import json
import os
import sys
import unittest

ROOT = os.path.join(os.path.dirname(__file__), "..")
sys.path.insert(0, os.path.join(ROOT, "server"))
import access  # noqa: E402
import db  # noqa: E402
import orgchart  # noqa: E402
import seed  # noqa: E402
import settings  # noqa: E402


class OrgChart(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.con = db.connect(":memory:")
        db.init_schema(cls.con)
        seed.run(cls.con, demo_staff=True)
        cls.ids = {r["full_name"]: r["id"] for r in db.rows(cls.con, "SELECT id, full_name FROM employees")}

    def test_every_person_and_function_imported(self):
        data = orgchart.load_file()
        for p in data["people"]:
            self.assertIn(p["name"], self.ids)
        self.assertEqual(db.one(self.con, "SELECT COUNT(*) AS n FROM org_functions")["n"], len(data["functions"]))

    def test_every_label_exists(self):
        data = orgchart.load_file()
        for lang in ("en", "zh-Hans"):
            with open(os.path.join(ROOT, "i18n", lang + ".json"), encoding="utf-8") as f:
                d = json.load(f)
            for u in data["units"]:
                self.assertIn("department." + u["code"], d)
            for f_ in data["functions"]:
                self.assertIn("orgfn." + f_["code"], d)

    def test_titles(self):
        t = {r["full_name"]: r["job_title"] for r in db.rows(self.con, "SELECT full_name, job_title FROM employees WHERE job_title IS NOT NULL")}
        self.assertEqual(t, {"Ven Chin": "CEO", "Ray": "COO", "Aggie Ye": "CMO"})

    def test_chain_and_heads(self):
        chain = [c["full_name"] for c in orgchart.chain(self.con, self.ids["Kenny"])]
        self.assertEqual(chain, ["Aggie Ye", "Ven Chin"])
        self.assertIn("COO", orgchart.heads_of(self.con, self.ids["Ray"]))

    def test_department_scope_includes_sub_departments(self):
        ray = db.one(self.con, "SELECT id FROM users WHERE employee_id = ?", (self.ids["Ray"],))
        legal = db.one(self.con, "SELECT id FROM departments WHERE code = 'LEGAL_COMPLIANCE'")["id"]
        self.assertTrue(len(orgchart.unit_and_below(self.con, legal)) >= 8)
        scope = access.scope_employee_ids(self.con, access.load_user(self.con, ray["id"]))
        self.assertTrue(scope is None or self.ids["Albus"] in scope)   # Retail Ops is a sub-department of COO

    def test_admins(self):
        import perms
        users = db.rows(self.con, "SELECT u.id, e.full_name FROM users u JOIN employees e ON e.id = u.employee_id")
        admins = {u["full_name"] for u in users
                  if perms.has(self.con, access.load_user(self.con, u["id"]), "ADMIN_PORTAL")}
        self.assertEqual(admins, {"Ven Chin", "Teo", "Ray", "HR Admin (Demo)"})   # + fictional HR test account
        aggie = db.one(self.con, "SELECT id FROM users WHERE employee_id = ?", (self.ids["Aggie Ye"],))
        self.assertFalse(settings.is_admin(self.con, access.load_user(self.con, aggie["id"])))

    def test_roster_changes(self):
        for gone in ("Louise Tan", "Luan", "Ivy"):
            self.assertNotIn(gone, self.ids)
        albus = db.one(self.con, """SELECT e.position_code, o.name AS outlet, m.full_name AS manager FROM employees e
            JOIN outlets o ON o.id = e.outlet_id JOIN employees m ON m.id = e.manager_id WHERE e.full_name = 'Albus'""")
        self.assertEqual((albus["position_code"], albus["outlet"], albus["manager"]), ("AREA_MANAGER", "OMI Chadstone", "Ray"))
        lvl = db.one(self.con, "SELECT u.perm_level FROM users u JOIN employees e ON e.id = u.employee_id WHERE e.full_name = 'Albus'")
        self.assertEqual(lvl["perm_level"], "AREA_MANAGER")
        legal = db.one(self.con, "SELECT head_employee_id FROM departments WHERE code = 'LEGAL_COMPLIANCE'")
        self.assertIsNone(legal["head_employee_id"])

    def test_real_people_have_no_generated_ratings(self):
        n = db.one(self.con, """SELECT COUNT(*) AS n FROM assessments a JOIN employees e ON e.id = a.employee_id
                                WHERE e.employee_no LIKE 'OMI%'""")["n"]
        self.assertEqual(n, 0)

    def test_anonymity_setting(self):
        self.assertEqual(settings.anonymous_groups(self.con), {"PEER", "DIRECT_REPORT"})
        settings.update(self.con, None, {"anon.MANAGER": True, "anon.PEER": False})
        self.assertEqual(settings.anonymous_groups(self.con), {"MANAGER", "DIRECT_REPORT"})
        user = {"employee_id": 5}
        self.assertTrue(access.hide_reviewer(user, {"employee_id": 5, "reviewer_type": "MANAGER"}, {"MANAGER"}))
        self.assertFalse(access.hide_reviewer(user, {"employee_id": 6, "reviewer_type": "MANAGER"}, {"MANAGER"}))
        self.assertEqual(settings.update(self.con, None, {"anon.SELF": True}), ["anon.SELF"])


if __name__ == "__main__":
    unittest.main()
