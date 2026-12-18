"""Section 3.0 Personal Happiness & Growth Journey.

Self assessments only. Completely separate from talent scoring: nothing here is imported
by scoring.py, and nothing in scoring.py reads these tables.
"""
from collections import OrderedDict, defaultdict

from db import rows, one

WEALTH = ["TIME", "RELATIONSHIP", "PHYSICAL", "MENTAL", "MONEY"]
# V3.1 3.1: examples on each of the five wealth cards
WEALTH_EXAMPLES = {
    "TIME": ["PERSONAL_TIME", "FAMILY_TIME", "WORK_LIFE_BALANCE", "TIME_FREEDOM"],
    "RELATIONSHIP": ["FAMILY_REL", "FRIENDSHIPS", "COLLEAGUE_REL", "MEANINGFUL"],
    "PHYSICAL": ["HEALTH", "FITNESS", "SLEEP", "ENERGY"],
    "MENTAL": ["EMOTIONAL", "LEARNING", "PERSONAL_GROWTH", "RESILIENCE"],
    "MONEY": ["FINANCIAL_SECURITY", "SAVINGS", "FINANCIAL_PLANNING", "FINANCIAL_FREEDOM"],
}
# V3.1 Three Happiness: 个人幸福 -> 顾客幸福 -> 公司幸福 (OMI purpose; development planning only, never scored)
THREE_HAPPINESS = [
    ("PERSONAL", ["TIME", "RELATIONSHIP", "PHYSICAL", "MENTAL", "MONEY"]),
    ("CUSTOMER", ["INNOVATION", "QUALITY", "PRICING", "ENVIRONMENT", "SERVICE"]),
    ("COMPANY", ["TRUST", "SYSTEM", "TALENT", "PROFIT", "LONG_TERM"]),
]
HAPPINESS_COMPONENTS = {a: cs for a, cs in THREE_HAPPINESS}
DEV_PROGRESS = ["NOT_STARTED", "IN_PROGRESS", "DONE", "FURTHER_IMPROVEMENT"]   # 改善进度
SATISFACTION = ["1", "2", "3", "4", "5"]
PROGRESS = ["SIG_WORSE", "SLIGHT_WORSE", "NO_CHANGE", "IMPROVED", "SIG_IMPROVED"]
PROGRESS_VALUE = {"SIG_WORSE": -2, "SLIGHT_WORSE": -1, "NO_CHANGE": 0, "IMPROVED": 1, "SIG_IMPROVED": 2}
PRIORITY = ["HIGH", "MEDIUM", "LOW"]
CORE_SKILLS = ["LEADERSHIP", "OPERATIONS", "CUSTOMER_EXPERIENCE", "PRODUCT_DEVELOPMENT", "MARKETING", "FINANCE",
               "PROCUREMENT", "DATA_ANALYSIS", "AI", "TECHNOLOGY", "PROJECT_MANAGEMENT", "COMMUNICATION",
               "TRAINING", "SALES", "OTHER"]
LEVELS = ["APPRENTICE", "GROWTH_MINDSET", "VALUE_CREATOR", "MASTERY"]
DEV_SKILLS = ["LEADERSHIP", "COMMUNICATION", "MARKETING", "FINANCE", "DATA_ANALYSIS", "AI", "PUBLIC_SPEAKING",
              "TRAINING", "PROJECT_MANAGEMENT", "SALES", "NEGOTIATION", "RECRUITMENT", "CONFLICT_RESOLUTION",
              "EMOTIONAL_REGULATION", "TIME_MANAGEMENT"]
DEV_SKILLS_MAX = 5
PRIORITY_SKILLS = ["LEADERSHIP", "COMMUNICATION", "AI", "FINANCE", "MARKETING", "SALES", "PUBLIC_SPEAKING",
                   "PEOPLE_DEVELOPMENT", "EMOTIONAL_REGULATION", "TIME_MANAGEMENT", "STRATEGIC_THINKING",
                   "PROJECT_MANAGEMENT", "PRODUCT_DEVELOPMENT", "OTHER"]


def meta():
    return {"wealth": WEALTH, "wealth_examples": WEALTH_EXAMPLES, "satisfaction": SATISFACTION,
            "progress": PROGRESS, "priority": PRIORITY, "core_skills": CORE_SKILLS, "levels": LEVELS,
            "dev_skills": DEV_SKILLS, "dev_skills_max": DEV_SKILLS_MAX, "priority_skills": PRIORITY_SKILLS,
            "dev_progress": DEV_PROGRESS, "three_happiness": [{"code": a, "items": cs} for a, cs in THREE_HAPPINESS],
            "voluntary": True}


# ---------------------------------------------------------------- validation / storage
def validate(reviewer_type, g):
    """Returns error dict. Section 3.0 is for Self assessments only (refused on any other type).
    V3.1 3.4: participation is voluntary, so any answer may be skipped; given answers must be valid."""
    if reviewer_type != "SELF":
        return {"growth": "not_allowed"} if g else {}
    errs = {}
    g = g or {}
    def bad(key, val, allowed):
        if val not in (None, "") and val not in allowed:
            errs["g." + key] = "invalid"
    w = g.get("wealth") or {}
    for code in WEALTH:
        row = w.get(code) or {}
        bad(code + ".satisfaction", row.get("satisfaction"), SATISFACTION)
        bad(code + ".target", row.get("target"), SATISFACTION)
        bad(code + ".progress", row.get("progress"), PROGRESS)
        bad(code + ".priority", row.get("priority"), PRIORITY)
    bad("core_skill", g.get("core_skill"), CORE_SKILLS)
    bad("current_level", g.get("current_level"), LEVELS)
    bad("target_level", g.get("target_level"), LEVELS)
    bad("core_progress", g.get("core_progress"), DEV_PROGRESS)
    bad("priority_wealth", g.get("priority_wealth"), WEALTH)
    bad("priority_skill", g.get("priority_skill"), PRIORITY_SKILLS)
    skills = g.get("skills") or []
    if not isinstance(skills, list) or len(set(skills)) > DEV_SKILLS_MAX or any(s not in DEV_SKILLS for s in skills):
        errs["g.skills"] = "max_5"
    for s, d in (g.get("skill_detail") or {}).items():
        bad("skill." + str(s), (d or {}).get("current_level"), LEVELS)
        bad("skill." + str(s), (d or {}).get("target_level"), LEVELS)
        bad("skill." + str(s), (d or {}).get("progress"), DEV_PROGRESS)
    return errs


def _v(x):
    return x if x not in ("", None) else None


def save(con, aid, g):
    g = g or {}
    w = g.get("wealth") or {}
    con.executemany("""INSERT INTO wealth_responses(assessment_id, wealth_code, satisfaction, target, progress_code, priority_code)
                       VALUES (?,?,?,?,?,?)""",
                    [(aid, c, int(w[c]["satisfaction"]) if _v(w[c].get("satisfaction")) else None,
                      int(w[c]["target"]) if _v(w[c].get("target")) else None,
                      _v(w[c].get("progress")), _v(w[c].get("priority")))
                     for c in WEALTH if any(_v((w.get(c) or {}).get(k)) for k in ("satisfaction", "target", "progress", "priority"))])
    con.execute("""INSERT INTO growth_profiles(assessment_id, core_skill, current_level, target_level, core_progress,
                   priority_wealth, priority_skill) VALUES (?,?,?,?,?,?,?)""",
                (aid, _v(g.get("core_skill")), _v(g.get("current_level")), _v(g.get("target_level")),
                 _v(g.get("core_progress")), _v(g.get("priority_wealth")), _v(g.get("priority_skill"))))
    det = g.get("skill_detail") or {}
    con.executemany("INSERT INTO growth_skills(assessment_id, skill_code, current_level, target_level, progress) VALUES (?,?,?,?,?)",
                    [(aid, s, _v((det.get(s) or {}).get("current_level")), _v((det.get(s) or {}).get("target_level")),
                      _v((det.get(s) or {}).get("progress"))) for s in sorted(set(g.get("skills") or []))])


def load(con, aid):
    p = one(con, "SELECT * FROM growth_profiles WHERE assessment_id = ?", (aid,))
    if not p:
        return None
    p["wealth"] = {r["wealth_code"]: {"satisfaction": r["satisfaction"], "target": r["target"],
                                      "progress": r["progress_code"], "priority": r["priority_code"]}
                   for r in rows(con, "SELECT * FROM wealth_responses WHERE assessment_id = ?", (aid,))}
    sk = rows(con, "SELECT * FROM growth_skills WHERE assessment_id = ? ORDER BY skill_code", (aid,))
    p["skills"] = [r["skill_code"] for r in sk]
    p["skill_detail"] = {r["skill_code"]: {"current_level": r["current_level"], "target_level": r["target_level"],
                                           "progress": r["progress"]} for r in sk}
    return p


def summary(g):
    """V3.1 3.3 Personal Happiness Summary: each wealth separately, the average over ANSWERED wealths, the
    target. The average is a personal reflection, not an objective measure of anyone's happiness."""
    if not g:
        return None
    w = g.get("wealth") or {}
    cur = [w[c]["satisfaction"] for c in WEALTH if c in w and w[c]["satisfaction"] is not None]
    tgt = [w[c]["target"] for c in WEALTH if c in w and w[c].get("target") is not None]
    return {"answered": len(cur), "average": _avg(cur), "target_average": _avg(tgt),
            "per_wealth": {c: {"current": (w.get(c) or {}).get("satisfaction"), "target": (w.get(c) or {}).get("target")}
                           for c in WEALTH}}


def latest_for_employee(con, eid):
    a = one(con, """SELECT a.id, c.year, c.period FROM assessments a JOIN review_cycles c ON c.id = a.cycle_id
                    JOIN growth_profiles g ON g.assessment_id = a.id
                    WHERE a.employee_id = ? AND a.reviewer_type = 'SELF' AND a.status = 'SUBMITTED'
                    ORDER BY c.start_date DESC, a.id DESC LIMIT 1""", (eid,))
    if not a:
        return None
    out = load(con, a["id"])
    out.update({"assessment_id": a["id"], "year": a["year"], "period": a["period"]})
    hist = rows(con, """SELECT c.year, c.period, w.wealth_code, w.satisfaction FROM wealth_responses w
                        JOIN assessments a ON a.id = w.assessment_id JOIN review_cycles c ON c.id = a.cycle_id
                        WHERE a.employee_id = ? AND a.reviewer_type = 'SELF' ORDER BY c.start_date, a.id""", (eid,))
    series = OrderedDict()
    for h in hist:
        series.setdefault("%d %s" % (h["year"], h["period"]), {})[h["wealth_code"]] = h["satisfaction"]
    out["history"] = [{"bucket": k, "wealth": v} for k, v in series.items()]
    out["summary"] = summary(out)
    return out


# ---------------------------------------------------------------- dashboards
def _filters(q):
    """Filter values from the query string: outlet_id, department_id, position_code, country_code."""
    out = {}
    for k in ("outlet_id", "department_id", "position_code", "country_code"):
        v = (q.get(k) or [""])[0]
        if v:
            out[k] = v
    return out


def _base(con, scope_sql_frag, scope_params, filters, cycle_id=None):
    """Latest self growth record per employee per cycle, with org fields (snapshot at assessment time)."""
    where = [scope_sql_frag, "a.reviewer_type = 'SELF'", "a.status = 'SUBMITTED'"]
    params = list(scope_params)
    if cycle_id:
        where.append("a.cycle_id = ?")
        params.append(cycle_id)
    col = {"outlet_id": "a.outlet_id", "department_id": "a.department_id", "position_code": "a.position_code",
           "country_code": "o.country_code"}
    for k, v in filters.items():
        where.append("%s = ?" % col[k])
        params.append(v)
    return rows(con, """
        SELECT a.id AS assessment_id, a.employee_id, a.cycle_id, c.year, c.period, c.start_date,
               a.outlet_id, o.name AS outlet_name, o.country_code, d.code AS department_code, a.position_code
        FROM assessments a JOIN review_cycles c ON c.id = a.cycle_id
        JOIN outlets o ON o.id = a.outlet_id JOIN departments d ON d.id = a.department_id
        JOIN growth_profiles g ON g.assessment_id = a.id
        WHERE %s AND a.id = (SELECT MAX(a2.id) FROM assessments a2 JOIN growth_profiles g2 ON g2.assessment_id = a2.id
                             WHERE a2.employee_id = a.employee_id AND a2.cycle_id = a.cycle_id AND a2.reviewer_type = 'SELF')
        ORDER BY c.start_date, a.id""" % " AND ".join(where), params)


def _wealth_rows(con, ids):
    out = defaultdict(dict)
    for i in range(0, len(ids), 500):
        chunk = ids[i:i + 500]
        for r in rows(con, "SELECT * FROM wealth_responses WHERE assessment_id IN (%s)" % ",".join("?" * len(chunk)), chunk):
            out[r["assessment_id"]][r["wealth_code"]] = r
    return out


def _avg(vs):
    vs = [v for v in vs if v is not None]
    return round(sum(vs) / len(vs), 2) if vs else None


def _group_key(r, by):
    if by == "outlet":
        return str(r["outlet_id"]), r["outlet_name"]
    if by == "department":
        return r["department_code"], r["department_code"]
    if by == "position":
        return r["position_code"], r["position_code"]
    return r["country_code"], r["country_code"]


def heatmap(con, frag, params, q, cycle_id, by):
    base = _base(con, frag, params, _filters(q), cycle_id)
    w = _wealth_rows(con, [r["assessment_id"] for r in base])

    def summarise(rs):
        out = {"n": len(rs), "satisfaction": {}, "progress": {}, "high_priority": {}}
        for c in WEALTH:
            vals = [w[r["assessment_id"]].get(c) for r in rs]
            vals = [v for v in vals if v]
            out["satisfaction"][c] = _avg([v["satisfaction"] for v in vals])
            out.setdefault("target", {})[c] = _avg([v.get("target") for v in vals])
            out["progress"][c] = _avg([PROGRESS_VALUE.get(v["progress_code"]) for v in vals])
            pv = [v for v in vals if v["priority_code"]]
            out["high_priority"][c] = round(100 * sum(v["priority_code"] == "HIGH" for v in pv) / len(pv)) if pv else None
        return out
    groups = OrderedDict()
    for r in sorted(base, key=lambda r: _group_key(r, by)[1]):
        k, label = _group_key(r, by)
        groups.setdefault(k, {"key": k, "label": label, "rows": []})["rows"].append(r)
    return {"by": by, "wealth": WEALTH, "org": summarise(base),
            "groups": [dict({"key": g["key"], "label": g["label"]}, **summarise(g["rows"])) for g in groups.values()]}


def _bucket(year, period, grain):
    if grain == "Y":
        return str(year)
    if grain == "H":
        return "%d %s" % (year, period if period.startswith("H") else ("H1" if period in ("Q1", "Q2") else "H2"))
    return "%d %s" % (year, period) if period.startswith("Q") else None


def trend(con, frag, params, q, grain):
    base = _base(con, frag, params, _filters(q))
    w = _wealth_rows(con, [r["assessment_id"] for r in base])
    buckets = OrderedDict()
    for r in base:
        b = _bucket(r["year"], r["period"], grain)
        if b:
            buckets.setdefault(b, defaultdict(list))[r["employee_id"]].append(r)
    series, prev = [], None
    for b in sorted(buckets):
        per_emp = buckets[b]
        point = {"bucket": b, "n": len(per_emp), "satisfaction": {}, "improved_pct": {}, "declined_pct": {}, "change": {}}
        for c in WEALTH:
            emp_avgs, imp, dec = [], 0, 0
            for rs in per_emp.values():
                vals = [w[r["assessment_id"]][c] for r in rs if c in w[r["assessment_id"]]]
                vals = [v for v in vals if v["satisfaction"] is not None]
                if not vals:
                    continue
                emp_avgs.append(_avg([v["satisfaction"] for v in vals]))
                pv = PROGRESS_VALUE.get(vals[-1]["progress_code"]) or 0
                imp += pv > 0
                dec += pv < 0
            n = len(emp_avgs)
            point["satisfaction"][c] = _avg(emp_avgs)
            point["improved_pct"][c] = round(100 * imp / n) if n else None
            point["declined_pct"][c] = round(100 * dec / n) if n else None
            pc = prev["satisfaction"][c] if prev else None
            point["change"][c] = round(point["satisfaction"][c] - pc, 2) if pc is not None and point["satisfaction"][c] is not None else None
        series.append(point)
        prev = point
    return {"grain": grain, "wealth": WEALTH, "series": series}


def interests(con, frag, params, q, cycle_id):
    base = _base(con, frag, params, _filters(q), cycle_id)
    ids = [r["assessment_id"] for r in base]
    def count(sql, codes):
        c = {k: 0 for k in codes}
        for i in range(0, len(ids), 500):
            chunk = ids[i:i + 500]
            for r in rows(con, sql % ",".join("?" * len(chunk)), chunk):
                if r["code"]:   # skipped answers are not counted
                    c[r["code"]] = c.get(r["code"], 0) + r["n"]
        return sorted([{"code": k, "n": v} for k, v in c.items()], key=lambda x: (-x["n"], x["code"]))
    return {
        "n": len(ids),
        "core_skills": count("SELECT core_skill AS code, COUNT(*) n FROM growth_profiles WHERE assessment_id IN (%s) GROUP BY 1", CORE_SKILLS),
        "dev_skills": count("SELECT skill_code AS code, COUNT(*) n FROM growth_skills WHERE assessment_id IN (%s) GROUP BY 1", DEV_SKILLS),
        "priority_wealth": count("SELECT priority_wealth AS code, COUNT(*) n FROM growth_profiles WHERE assessment_id IN (%s) GROUP BY 1", WEALTH),
        "priority_skills": count("SELECT priority_skill AS code, COUNT(*) n FROM growth_profiles WHERE assessment_id IN (%s) GROUP BY 1", PRIORITY_SKILLS),
    }


def mastery(con, frag, params, q, cycle_id):
    base = _base(con, frag, params, _filters(q), cycle_id)
    prof = {}
    ids = [r["assessment_id"] for r in base]
    for i in range(0, len(ids), 500):
        chunk = ids[i:i + 500]
        for r in rows(con, "SELECT * FROM growth_profiles WHERE assessment_id IN (%s)" % ",".join("?" * len(chunk)), chunk):
            prof[r["assessment_id"]] = r
    groups = OrderedDict()
    total = {"current": {l: 0 for l in LEVELS}, "target": {l: 0 for l in LEVELS}, "moving_up": 0, "n": 0}
    for r in sorted(base, key=lambda r: r["department_code"]):
        p = prof[r["assessment_id"]]
        if not (p["current_level"] and p["target_level"]):
            continue
        g = groups.setdefault(r["department_code"], {"key": r["department_code"], "n": 0,
                                                     "current": {l: 0 for l in LEVELS}, "target": {l: 0 for l in LEVELS},
                                                     "moving_up": 0})
        for bucket in (g, total):
            bucket["n"] += 1
            bucket["current"][p["current_level"]] += 1
            bucket["target"][p["target_level"]] += 1
            bucket["moving_up"] += LEVELS.index(p["target_level"]) > LEVELS.index(p["current_level"])
    return {"levels": LEVELS, "groups": list(groups.values()), "total": total}
