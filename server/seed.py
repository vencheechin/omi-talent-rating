"""Seed data. Run automatically by `app.py --seed` on an empty database.

The real organisation comes from the org chart (org/org_chart.json). Real people NEVER get generated ratings.

demo_staff=True (default, the public demo) adds fictional outlet teams, every name tagged "(Demo)", with
two years of generated quarterly assessments so dashboards and analytics have something to show.
demo_staff=False gives only the real organisation with no ratings (for go-live)."""
import random

import analytics
import assessments
import growth
import orgchart
import questionnaire as qn
from db import rows

COUNTRIES = ["AU"]
OUTLETS = [  # code, name, country, is_hq
    ("HQ", "OMI HQ", "AU", 1),
    ("AU01", "OMI 380", "AU", 0), ("AU02", "OMI Chatswood", "AU", 0),
    ("AU03", "OMI Chadstone", "AU", 0), ("AU04", "OMI Canberra", "AU", 0),
]
SURNAMES = ["Tan", "Lim", "Lee", "Ng", "Wong", "Chan", "Goh", "Ong", "Teo", "Koh", "Chua", "Ho", "Yeo", "Low",
            "Sim", "Chong", "Lau", "Chen", "Wang", "Zhang", "Liu", "Kumar", "Rahman", "Ismail", "Abdullah"]
GIVEN = ["Wei Ming", "Mei Ling", "Jun Hao", "Xin Yi", "Kai Wen", "Hui Min", "Jia Hui", "Zhi Hao", "Siew Lan",
         "Aaron", "Bryan", "Chloe", "Daniel", "Elaine", "Faith", "Gabriel", "Hannah", "Ivan", "Jasmine",
         "Kelvin", "Lydia", "Marcus", "Nicole", "Priya", "Rizal", "Siti", "Farah", "Arjun", "Yong Jie", "Li Na"]
CYCLES = [(2025, "Q1"), (2025, "Q2"), (2025, "Q3"), (2025, "Q4"),
          (2026, "Q1"), (2026, "Q2"), (2026, "Q3"), (2026, "Q4")]
DEV_ACTIONS = ["Shadow the OIC on two closing shifts a month.", "Complete the customer-recovery SOP refresher.",
               "Lead the weekly team huddle for one quarter.", "Pair with a senior colleague on stock planning.",
               "Join the food-safety coaching session.", "Practise giving feedback using the SBI model."]
EXAMPLES = ["Covered two extra shifts during peak season and trained a new hire.",
            "Proposed a new prep checklist that cut wastage.",
            "Calmly resolved a customer complaint and followed up the next day.",
            "Shared the closing SOP with the new outlet team."]
DEV_EXAMPLES = ["Needs to give feedback earlier instead of waiting for issues to grow.",
                "Should share knowledge with juniors more often.",
                "Can improve follow-through on agreed actions."]


def run(con, rng_seed=7, demo_staff=True):
    rng = random.Random(rng_seed)
    pick = random.Random(rng_seed + 1)   # strength / development choices: own stream, so the ratings stay as before
    used = set()

    def name():
        while True:
            n = "%s %s" % (rng.choice(SURNAMES), rng.choice(GIVEN))
            if n not in used:
                used.add(n)
                return n

    for c in COUNTRIES:
        con.execute("INSERT OR IGNORE INTO countries(code) VALUES (?)", (c,))
    outlet = {}
    for code, nm, cc, hq in OUTLETS:
        outlet[code] = con.execute("INSERT INTO outlets(code, name, country_code, is_hq) VALUES (?,?,?,?)",
                                   (code, nm, cc, hq)).lastrowid

    # Real organisation (HQ) from the Org Chart module. These people get NO generated ratings:
    # demo scores are only created for the fictional outlet teams below (demo_staff=True only).
    keys = orgchart.import_chart(con, orgchart.load_file(), outlet["HQ"], outlet)
    dept = {r["code"]: r["id"] for r in rows(con, "SELECT id, code FROM departments")}
    counter = [0]
    people = []   # (emp_id, role, traits)

    def traits(arch):
        base = {"core": (4.6, 4.6, 4.6), "risk": (2.6, 3.6, 4.6), "seed": (4.5, 4.4, 2.8),
                "weak": (2.7, 2.8, 2.8)}.get(arch)
        if not base:
            base = tuple(rng.uniform(3.0, 4.6) for _ in range(3))
        drift = rng.uniform(-0.06, 0.1)
        g = rng.gauss(0.25, 0.3)           # how generously this person rates themselves
        return {"m": base[0], "p": base[1], "a": base[2], "drift": drift,
                "self": {"M": g, "P": g, "A": g, "L": g, "AM": g}, "sub": rng.gauss(-0.05, 0.25), "items": {}}

    for key, eid in keys.items():
        e = rows(con, "SELECT e.manager_id, e.position_code, u.id AS uid FROM employees e JOIN users u ON u.employee_id = e.id "
                      "WHERE e.id = ?", (eid,))[0]
        people.append({"id": eid, "uid": e["uid"], "pos": e["position_code"], "manager": e["manager_id"],
                       "traits": traits(None), "named": True, "real": True})
    ray = keys["RAY"]
    coo_u = next(p["uid"] for p in people if p["id"] == ray)
    if not demo_staff:
        import datetime
        today = datetime.date.today()
        assessments.get_or_create_cycle(con, today.year, "Q%d" % ((today.month - 1) // 3 + 1))   # current cycle
        con.commit()
        return

    def emp(outlet_code, dept_code, pos, manager, role, archetype=None, full_name=None, level=None):
        counter[0] += 1
        eid = con.execute("""INSERT INTO employees(employee_no, full_name, outlet_id, department_id, position_code,
                             manager_id, hire_date) VALUES (?,?,?,?,?,?,?)""",
                          ("D%04d" % counter[0], full_name or name() + " (Demo)", outlet[outlet_code], dept[dept_code], pos, manager,
                           "%d-%02d-01" % (rng.randint(2015, 2024), rng.randint(1, 12)))).lastrowid
        uid = con.execute("INSERT INTO users(employee_id, role, perm_level) VALUES (?,?,?)",
                          (eid, role, level or {"OIC": "OIC", "AREA_MANAGER": "AREA_MANAGER"}.get(pos, "EMPLOYEE"))).lastrowid
        people.append({"id": eid, "uid": uid, "pos": pos, "manager": manager, "traits": traits(archetype),
                       "named": bool(full_name), "real": False})
        return eid, uid

    # Fictional demo outlet teams (the org chart lists HQ functions only). OICs report to the COO
    # (Retail Ops: PIC Management). Albus (real person, org_chart.json) is Area Manager in charge of
    # OMI Chadstone (AU03), so the AU03 OIC reports to Albus. Albus gets no generated ratings.
    # V3.0 test accounts (fictional): an HR administrator at HQ and an Area Manager for AU04
    emp("HQ", "PAYROLL_ADMIN", "HQ_STAFF", keys["DEMI"], "EMPLOYEE", full_name="HR Admin (Demo)", level="HQ_ADMIN")
    area_mgr, _ = emp("AU04", "RETAIL_OPS", "AREA_MANAGER", ray, "MANAGER", "core", full_name="Area Manager (Demo)")
    albus_id = keys.get("ALBUS")
    for o in ("AU01", "AU02", "AU03", "AU04"):
        named = o == "AU01"
        boss = albus_id if o == "AU03" and albus_id else area_mgr if o == "AU04" else ray
        oic, _ = emp(o, "RETAIL_OPS", "OIC", boss, "MANAGER",
                     rng.choice([None, "core"]))
        sup, _ = emp(o, "RETAIL_OPS", "SUPERVISOR", oic, "MANAGER" if named else "EMPLOYEE",
                     full_name=None)
        if named:
            # Albus: others see strong Ability but weaker Mindset; Albus sees the opposite
            t = people[-1]["traits"]
            t.update({"m": 3.4, "p": 3.8, "a": 4.5, "drift": 0.0,
                      "self": {"M": 1.25, "P": 0.75, "A": -0.85, "L": 0.2, "AM": 0},
                      "sub": -0.1, "items": {("DIRECT_REPORT", "M4"): -0.6, ("DIRECT_REPORT", "M5"): -0.7}})
        emp(o, "RETAIL_OPS", "MOD", oic, "EMPLOYEE")
        for i in range(4):
            emp(o, "RETAIL_OPS", "FOH", sup if named else oic, "EMPLOYEE",
                rng.choice(["core", "risk", "seed", "weak", None, None, None, None, None]))
        for i in range(3):
            emp(o, "RETAIL_OPS", "BOH", oic, "EMPLOYEE",
                rng.choice(["core", "risk", "seed", None, None, None, None]))

    # ---- assessments
    pos_rows = {p["code"]: p for p in rows(con, "SELECT * FROM positions")}
    emp_rows = {e["id"]: e for e in rows(con, "SELECT * FROM employees")}

    def rating(mu):
        if rng.random() < 0.03:
            return "NO"
        return str(max(1, min(5, int(round(mu + rng.gauss(0, 0.55))))))

    def answers(p, step, kind="MANAGER", version=None):
        """Ratings as seen by one rater group: true level + that group's lens + noise."""
        t = p["traits"]
        shift = t["drift"] * step
        mu = {"M": t["m"] + shift, "P": t["p"] + shift, "A": t["a"] + shift, "L": t["a"] + shift - 0.2,
              "AM": t["a"] + shift - 0.1}
        rater = rng.gauss(0, 0.2) if kind == "PEER" else 0
        e = emp_rows[p["id"]]
        codes = qn.questions_for(e["position_code"], e["job_title"], version)
        out = {}
        for q in codes:
            sec = "M" if q[0] == "C" and q[1].isdigit() else \
                q[0] if q[0] in "MPA" and q[1].isdigit() else "AM" if q.startswith("AM") else "L"
            lens = t["self"][sec] if kind == "SELF" else t["sub"] if kind == "DIRECT_REPORT" else rater
            out[q] = rating(mu[sec] + lens + t["items"].get((kind, q), 0))
        return out

    # ---- Section 3.0 personal growth (self only): each person has stable wealth levels that drift
    POPULAR = ["LEADERSHIP", "AI", "COMMUNICATION", "TIME_MANAGEMENT", "PUBLIC_SPEAKING", "DATA_ANALYSIS",
               "EMOTIONAL_REGULATION", "FINANCE"]
    CORE_BY_POS = {"FOH": ["CUSTOMER_EXPERIENCE", "OPERATIONS", "SALES"], "BOH": ["OPERATIONS", "PRODUCT_DEVELOPMENT"],
                   "MOD": ["OPERATIONS", "LEADERSHIP"], "SUPERVISOR": ["LEADERSHIP", "OPERATIONS", "TRAINING"],
                   "OIC": ["LEADERSHIP", "OPERATIONS"], "AREA_MANAGER": ["LEADERSHIP", "DATA_ANALYSIS"],
                   "HQ_STAFF": ["FINANCE", "MARKETING", "TECHNOLOGY", "PROCUREMENT", "TRAINING", "AI"],
                   "HQ_MANAGER": ["PROJECT_MANAGEMENT", "LEADERSHIP", "FINANCE"], "DIC": ["LEADERSHIP"],
                   "EXECUTIVE": ["LEADERSHIP"]}
    for p in people:
        pos = emp_rows[p["id"]]["position_code"]
        lvl = min(3, max(0, int(round(p["traits"]["a"] - 2.6 + rng.uniform(-0.6, 0.6)))))
        p["growth"] = {"wealth": {w: rng.uniform(2.3, 4.6) for w in growth.WEALTH},
                       "trend": {w: rng.uniform(-0.12, 0.15) for w in growth.WEALTH},
                       "core": rng.choice(CORE_BY_POS.get(pos, growth.CORE_SKILLS)), "level": lvl,
                       "skills": rng.sample(POPULAR[:5], 2) + rng.sample(growth.DEV_SKILLS, rng.randint(0, 3)),
                       "prev": {}}
    # Albus: money and time are squeezed, mental wealth improving
    albus = next((p for p in people if p["named"] and emp_rows[p["id"]]["full_name"] == "Albus"), None)
    if albus:
        albus["growth"].update({"wealth": {"TIME": 2.4, "RELATIONSHIP": 3.9, "PHYSICAL": 3.2, "MENTAL": 3.1, "MONEY": 2.7},
                                "trend": {"TIME": -0.05, "RELATIONSHIP": 0.05, "PHYSICAL": 0.0, "MENTAL": 0.15, "MONEY": 0.03},
                                "core": "LEADERSHIP", "level": 1,
                                "skills": ["EMOTIONAL_REGULATION", "CONFLICT_RESOLUTION", "TIME_MANAGEMENT", "PUBLIC_SPEAKING"]})

    def growth_payload(p, step):
        G = p["growth"]
        sat = {}
        for w in growth.WEALTH:
            v = G["wealth"][w] + G["trend"][w] * step + rng.gauss(0, 0.35)
            sat[w] = max(1, min(5, int(round(v))))
        wealth = {}
        for w in growth.WEALTH:
            before = G["prev"].get(w, sat[w])
            d = sat[w] - before + rng.choice([0, 0, 0, 1, -1]) * 0.6
            prog = "SIG_IMPROVED" if d >= 1.5 else "IMPROVED" if d >= 0.5 else "NO_CHANGE" if d > -0.5 else \
                "SLIGHT_WORSE" if d > -1.5 else "SIG_WORSE"
            pri = "HIGH" if sat[w] <= 2 else "MEDIUM" if sat[w] == 3 else rng.choice(["LOW", "MEDIUM"])
            wealth[w] = {"satisfaction": str(sat[w]), "progress": prog, "priority": pri}
        if step % 4 == 3:
            G["prev"] = dict(sat)          # "compared with 12 months ago"
        elif not G["prev"]:
            G["prev"] = dict(sat)
        lvl = min(3, G["level"] + (1 if step >= 6 and rng.random() < 0.15 else 0))
        lowest = min(growth.WEALTH, key=lambda w: sat[w] + rng.random() * 0.5)
        skills = list(dict.fromkeys(G["skills"]))[:5]
        ps = rng.choice([s for s in skills if s in growth.PRIORITY_SKILLS] or ["LEADERSHIP"])
        # V3.1: 12-month targets, expertise / skill progress, and some voluntary skips (own random stream)
        for w in growth.WEALTH:
            wealth[w]["target"] = str(min(5, sat[w] + pick.choice([0, 1, 1, 2])))
            if pick.random() < 0.06:
                wealth[w] = {k: "" for k in wealth[w]}          # skipped this wealth
            elif pick.random() < 0.08:
                wealth[w]["target"] = ""
        prog = lambda: pick.choice(["NOT_STARTED", "IN_PROGRESS", "IN_PROGRESS", "DONE", "FURTHER_IMPROVEMENT"])
        detail = {s: {"current_level": growth.LEVELS[max(0, lvl - pick.choice([0, 1, 1]))],
                      "target_level": growth.LEVELS[min(3, lvl + pick.choice([0, 1]))], "progress": prog()} for s in skills}
        return {"wealth": wealth, "core_skill": G["core"], "current_level": growth.LEVELS[lvl],
                "target_level": growth.LEVELS[min(3, lvl + rng.choice([0, 1, 1]))], "skills": skills,
                "priority_wealth": lowest, "priority_skill": ps, "core_progress": prog(), "skill_detail": detail}

    # V3.2 demo evidence (Behaviour -> Results -> Sustainable Impact): classifications only, never scores
    ACTION_FOR = {"M": ["HELPING", "RECOGNISING", "FEEDBACK", "RESPECTFUL", "LONG_TERM"], "P": ["OWNERSHIP", "SOLVING",
                  "IMPROVING", "EXTRA_VALUE"], "A": ["SOLVING", "SHARING", "DEVELOPING", "SYSTEMS", "IMPROVING"],
                  "C": ["RESPECTFUL", "FEEDBACK"]}
    SPECIAL = {"A8": "DEVELOPING", "A7": "SYSTEMS", "P6": "EXTRA_VALUE", "A9": "SOLVING", "A10": "SHARING", "M11": "LONG_TERM"}
    SRC = {"MANAGER": ["DIRECT_OBSERVATION", "DIRECT_OBSERVATION", "KPI_RECORD", "SOP_QUALITY_RECORD",
                       "CUSTOMER_FEEDBACK", "COACHING_TRAINING_RECORD", "PROJECT_RESULT"],
           "PEER": ["DIRECT_OBSERVATION", "PEER_FEEDBACK"], "DIRECT_REPORT": ["DIRECT_OBSERVATION", "SUBORDINATE_FEEDBACK"]}

    def demo_evidence(ans, kind):
        out = {}
        for q, r in ans.items():
            chance = 0.7 if r in ("1", "5") else 0.12 if r == "4" else 0.03
            if r == "NO" or pick.random() > chance or not q[0] in "MPAC" or not q[1].isdigit():
                continue
            if r in ("1", "2"):
                lv, oc = pick.choice(["BEHAVIOUR", "INSUFFICIENT"]), "NO_RESULT"
            else:
                lv = pick.choice(["BEHAVIOUR", "RESULT", "RESULT"] + (["SUSTAINED", "SUSTAINED"] if r == "5" else []))
                oc = pick.choice(qn.EVIDENCE_OUTCOMES[:9]) if lv != "BEHAVIOUR" else pick.choice(qn.EVIDENCE_OUTCOMES)
            out[q] = {"level": lv, "action": SPECIAL.get(q) or pick.choice(ACTION_FOR[q[0]]),
                      "outcome": oc if lv != "INSUFFICIENT" else "", "type": pick.choice(SRC.get(kind, SRC["MANAGER"])),
                      "note": pick.choice(["", "", "Seen on the closing shift, Oct.", "Weekly KPI review.",
                                           "Coached two new hires to work independently.", "New prep checklist now used by all shifts."])}
        return out

    by_id = {p["id"]: p for p in people}
    reports_of = {}
    for p in people:
        reports_of.setdefault(p["manager"], []).append(p)

    cycle_ids = []
    for step, (year, period) in enumerate(CYCLES):
        cycle_id = assessments.get_or_create_cycle(con, year, period)
        cycle_ids.append(cycle_id)
        end = rows(con, "SELECT end_date FROM review_cycles WHERE id = ?", (cycle_id,))[0]["end_date"]
        last = step == len(CYCLES) - 1
        for p in people:
            if p["manager"] is None or p["real"]:
                continue
            if last and not p["named"] and rng.random() < 0.12:
                continue   # still pending in the current cycle
            e = emp_rows[p["id"]]
            base = {"employee_id": p["id"], "outlet_id": e["outlet_id"], "department_id": e["department_id"],
                    "position_code": e["position_code"], "year": year, "period": period}
            mgr_uid = next(x["uid"] for x in people if x["id"] == p["manager"])
            # history before the latest cycle was answered on the V3.0 26-question set (no A9 / A10)
            ver = None if last else "2026.2"
            def payload(kind):
                extra = {"growth": growth_payload(p, step)} if kind == "SELF" else {}
                ans = answers(p, step, kind, ver)
                rng.random(), rng.random()   # keep the main stream's length, so the demo ratings / Nine Box mix stay put
                strength = pick.choice(qn.STRENGTH_OPTIONS)
                if kind != "SELF" and step >= len(CYCLES) - 3:
                    extra["evidence"] = demo_evidence(ans, kind)
                if strength == "P05":
                    extra["value_outcome"] = pick.choice(qn.VALUE_OUTCOMES)
                    extra["value_evidence"] = pick.choice(["", "Weekly sales report, week 32", "Wastage log Q3",
                                                           "Customer survey score +0.4"])
                return dict(base, reviewer_type=kind, answers=ans, **extra,
                            biggest_strength=strength,
                            biggest_development=pick.choice(qn.STRENGTH_OPTIONS),
                            outstanding_example=rng.choice(EXAMPLES) if rng.random() < 0.4 else "",
                            development_example=rng.choice(DEV_EXAMPLES) if rng.random() < 0.3 else "")
            assessments.save(con, payload("MANAGER"), p["manager"], mgr_uid, end + "T09:00:00Z", refresh=False,
                             require_evidence=False, version=ver)
            # every cycle: self assessment (includes Section 3.0 Personal Happiness & Growth)
            if p["named"] or rng.random() < 0.85:
                assessments.save(con, payload("SELF"), p["id"], p["uid"], end + "T08:00:00Z", refresh=False,
                                 require_evidence=False, version=ver)
            if step >= len(CYCLES) - 2:
                # full 360 in the last two cycles: self (above), up to 3 peers, up to 4 subordinates
                peers = [x for x in reports_of.get(p["manager"], []) if x["id"] != p["id"] and not x["real"]]
                for x in rng.sample(peers, min(3, len(peers))):
                    assessments.save(con, payload("PEER"), x["id"], x["uid"], end + "T10:00:00Z", refresh=False,
                                     require_evidence=False, version=ver)
                subs = reports_of.get(p["id"], [])
                for x in rng.sample(subs, min(4, len(subs))):
                    assessments.save(con, payload("DIRECT_REPORT"), x["id"], x["uid"], end + "T11:00:00Z", refresh=False,
                                     require_evidence=False, version=ver)
        analytics.refresh_aggregations(con, cycle_id)

    # ---- V3.0 cycle states: earlier cycles closed and results released; the latest cycle is open
    for cid in cycle_ids[:-1]:
        con.execute("UPDATE review_cycles SET status = 'CLOSED', results_released = 1, closed_at = end_date || 'T18:00:00Z' "
                    "WHERE id = ?", (cid,))
    import workflow
    for cid in cycle_ids:   # assignments: what was submitted is COMPLETED; the open cycle has pending ones
        for a in rows(con, "SELECT id, employee_id, reviewer_employee_id, reviewer_type FROM assessments WHERE cycle_id = ?", (cid,)):
            con.execute("""INSERT OR IGNORE INTO reviewers(cycle_id, employee_id, reviewer_employee_id, reviewer_type,
                           status, assessment_id) VALUES (?,?,?,?, 'COMPLETED', ?)""",
                        (cid, a["employee_id"], a["reviewer_employee_id"], a["reviewer_type"], a["id"]))
    workflow.generate_assignments(con, cycle_ids[-1], None)
    # Development plans (fictional staff only) from the latest closed cycle, plus older plans already verified
    # (V3.1 Three Happiness contribution + progress, V3.2 development results verification)
    import growth as G3
    prev = cycle_ids[-2]
    for cyc in (cycle_ids[-3], prev):
        older = cyc != prev
        for r in rows(con, """SELECT f.employee_id, f.reviewer_employee_id, a.biggest_strength, a.biggest_development,
                              a.value_outcome FROM v_official_results f JOIN assessments a ON a.id = f.assessment_id
                              WHERE f.cycle_id = ? ORDER BY f.employee_id""", (cyc,)):
            if by_id.get(r["employee_id"], {}).get("real") or (rng if not older else pick).random() > 0.45:
                continue
            area = pick.choice(["PERSONAL", "CUSTOMER", "CUSTOMER", "COMPANY", "COMPANY"])
            comp = pick.choice(G3.HAPPINESS_COMPONENTS[area])
            if older:
                progress = pick.choice(["DONE", "DONE", "IN_PROGRESS", "FURTHER_IMPROVEMENT"])
                ver = pick.choice(["NO_IMPROVEMENT", "PARTIAL", "PARTIAL", "ACHIEVED", "ACHIEVED", "SUSTAINED"])
                note = pick.choice(["", "Now runs the closing checklist without prompting.", "KPI held for two quarters.",
                                    "Coached a new FOH to work independently."])
            else:
                progress = (rng.choice(["NOT_STARTED", "IN_PROGRESS", "IN_PROGRESS", "DONE"]) if pick.random() > 0.15
                            else "FURTHER_IMPROVEMENT")
                ver, note = None, ""
            approval = "APPROVED" if older else rng.choice(["APPROVED", "APPROVED", "PROPOSED"])
            follow = (rng if not older else pick).choice([None, "Check-in booked for next month.", "Good progress on shift handovers."])
            con.execute("""INSERT INTO development_plans(employee_id, cycle_id, strength, development_area, action,
                           responsible_employee_id, target_date, progress, approval, follow_up, created_by, updated_at,
                           contribution_area, contribution_component, value_outcome, verification, verification_note,
                           verified_cycle_id, verified_by)
                           VALUES (?,?,?,?,?,?,?,?,?,?,?,datetime('now'),?,?,?,?,?,?,?)""",
                        (r["employee_id"], cyc, r["biggest_strength"], r["biggest_development"],
                         (rng if not older else pick).choice(DEV_ACTIONS), r["reviewer_employee_id"],
                         "2026-09-30" if older else "2027-03-31", progress, approval, follow, coo_u, area, comp,
                         r["value_outcome"], ver, note or None, prev if older else None, coo_u if older else None))

    # ---- pipeline + turnover risk for the last two cycles
    nominate = {"FOH": "SUPERVISOR", "BOH": "SUPERVISOR", "MOD": "SUPERVISOR", "SUPERVISOR": "OIC",
                "OIC": "AREA_MANAGER", "HQ_STAFF": "HQ_MANAGER", "AREA_MANAGER": "DIC"}
    for cycle_id in cycle_ids[-2:]:
        res = {r["employee_id"]: r for r in rows(con, "SELECT * FROM v_official_results WHERE cycle_id = ?", (cycle_id,))}
        for p in people:
            r = res.get(p["id"])
            if not r or p["real"]:
                continue
            pos = emp_rows[p["id"]]["position_code"]
            if pos in nominate and r["box_code"] in ("CORE_TALENT", "POTENTIAL_STOCK", "MAIN_FORCE"):
                readiness = "6M" if r["box_code"] == "CORE_TALENT" else ("12M" if r["ability"] >= 4.0 else "24M")
                con.execute("""INSERT INTO talent_pipeline(cycle_id, employee_id, target_role, readiness,
                               nominated_by_user_id, updated_at) VALUES (?,?,?,?,?,datetime('now'))""",
                            (cycle_id, p["id"], nominate[pos], readiness, coo_u))
                if pos in ("AREA_MANAGER", "OIC") and r["box_code"] == "CORE_TALENT":
                    con.execute("""INSERT INTO talent_pipeline(cycle_id, employee_id, target_role, readiness,
                                   successor_for_id, nominated_by_user_id, updated_at)
                                   VALUES (?,?,'SUCCESSOR','12M',?,?,datetime('now'))""",
                                (cycle_id, p["id"], p["manager"], coo_u))
            x = rng.random()
            lvl = "HIGH" if x < 0.08 else "MEDIUM" if x < 0.25 else "LOW"
            con.execute("""INSERT INTO turnover_risk(cycle_id, employee_id, level, updated_by_user_id, updated_at)
                           VALUES (?,?,?,?,datetime('now'))""", (cycle_id, p["id"], lvl, coo_u))
    con.commit()
