"""V3.1 / V3.2: talent capability, demonstrated evidence, development progress and HQ
"Talent Contribution & Growth" analytics.

Nothing here changes a score or a Nine-Box box. Evidence levels (Behaviour -> Results -> Sustainable
Impact) are classifications only. Three Happiness contributions describe development plans only.
Five Types of Wealth answers are never read here one by one (see growth.py / happiness dashboards).
"""
from collections import Counter, OrderedDict

import growth
import questionnaire as qn
import workflow
from db import one, rows

_EV = ("x.evidence_type IS NOT NULL OR x.evidence_note IS NOT NULL OR x.evidence_level IS NOT NULL "
       "OR x.evidence_action IS NOT NULL OR x.evidence_outcome IS NOT NULL")


# ---------------------------------------------------------------- employee profile
def profile(con, eid, released_only):
    """Panels 1-3 of the employee profile (Panel 4, Personal Happiness, follows growth privacy elsewhere)."""
    rel = "AND c.results_released = 1" if released_only else ""
    res = rows(con, """SELECT f.*, c.year, c.period FROM v_official_results f JOIN review_cycles c ON c.id = f.cycle_id
                       WHERE f.employee_id = ? %s ORDER BY c.start_date""" % rel, (eid,))
    latest = res[-1] if res else None
    out = {"talent": None, "capability": None, "evidence": [], "plans": [], "capability_history": []}
    if latest:
        out["talent"] = {k: latest[k] for k in ("year", "period", "cycle_id", "mindset", "passion", "ability",
                                                "box_code", "questionnaire_version")}
        out["talent"]["final_box"] = workflow.final_box(con, latest["cycle_id"], eid)
        out["talent"]["confidence"] = workflow.confidence(con, latest["cycle_id"], eid)
        aid = latest["assessment_id"]
        out["capability"] = {
            "value_creation": latest["value_creation"], "master_many": latest["master_many"],
            "key": {c: workflow.competency_score(con, aid, {"VALUE_CREATION": "P05", "MASTER_MANY": "A07",
                                                            "PEOPLE_DEV": "A06", "SYSTEM_IMPROVEMENT": "A05",
                                                            "CULTURE_INFLUENCE": "M06"}[c])
                    for c in qn.KEY_COMPETENCIES},
            "role": one(con, "SELECT role_set, score, level FROM role_scores WHERE assessment_id = ?", (aid,)),
            "strength": latest["biggest_strength"], "development": latest["biggest_development"],
            "questionnaire_version": latest["questionnaire_version"]}
        out["capability_history"] = [{"year": r["year"], "period": r["period"], "value_creation": r["value_creation"],
                                      "master_many": r["master_many"], "version": r["questionnaire_version"]} for r in res]
    # Demonstrated evidence: structured fields only, by reviewer group (never reviewer names)
    out["evidence"] = rows(con, """SELECT c.year, c.period, a.reviewer_type, x.question_code, x.rating_code,
            x.evidence_level, x.evidence_action, x.evidence_outcome, x.evidence_type, x.evidence_note
            FROM responses x JOIN assessments a ON a.id = x.assessment_id JOIN review_cycles c ON c.id = a.cycle_id
            WHERE a.employee_id = ? AND a.status = 'SUBMITTED' AND a.superseded_by IS NULL AND a.reviewer_type <> 'SELF'
            AND (%s) %s ORDER BY c.start_date DESC, x.question_code LIMIT 40""" % (_EV, rel), (eid,))
    plans = rows(con, """SELECT p.*, c.year, c.period, r.full_name AS responsible_name, vc.year AS v_year, vc.period AS v_period
                         FROM development_plans p JOIN review_cycles c ON c.id = p.cycle_id
                         LEFT JOIN employees r ON r.id = p.responsible_employee_id
                         LEFT JOIN review_cycles vc ON vc.id = p.verified_cycle_id
                         WHERE p.employee_id = ? AND p.approval = 'APPROVED' ORDER BY c.start_date DESC, p.id DESC""", (eid,))
    for p in plans:
        off = one(con, "SELECT assessment_id FROM v_official_results WHERE cycle_id = ? AND employee_id = ?", (p["cycle_id"], eid))
        p["score_then"] = workflow.competency_score(con, off and off["assessment_id"], p["development_area"])
        p["score_now"] = workflow.competency_score(con, latest and latest["assessment_id"], p["development_area"])
    out["plans"] = plans
    return out


# ---------------------------------------------------------------- HQ analytics
def _where(scope_frag, scope_params, q, cycle_id, alias="a"):
    w = ["%s.status = 'SUBMITTED'" % alias, "%s.superseded_by IS NULL" % alias, scope_frag]
    p = list(scope_params)
    if cycle_id:
        w.append("%s.cycle_id = ?" % alias)
        p.append(cycle_id)
    for k, col in (("outlet_id", "outlet_id"), ("department_id", "department_id"), ("position_code", "position_code"),
                   ("reviewer_type", "reviewer_type")):
        v = (q.get(k) or [""])[0]
        if v:
            w.append("%s.%s = ?" % (alias, col))
            p.append(v)
    return " AND ".join(w), p


def dashboard(con, scope_frag, scope_params, q, cycle_id, happiness_ok, min_group):
    w, p = _where(scope_frag, scope_params, q, cycle_id)
    # 8.1 evidence coverage
    cov = one(con, """SELECT COUNT(DISTINCT a.id) AS n,
                      COUNT(DISTINCT CASE WHEN %s THEN a.id END) AS with_ev
                      FROM assessments a JOIN responses x ON x.assessment_id = a.id WHERE %s""" % (_EV, w), p)
    lv = Counter({r["evidence_level"]: r["n"] for r in rows(con, """SELECT x.evidence_level, COUNT(*) n FROM responses x
              JOIN assessments a ON a.id = x.assessment_id WHERE %s AND x.evidence_level IS NOT NULL GROUP BY 1""" % w, p)})
    src = {r["evidence_type"]: r["n"] for r in rows(con, """SELECT x.evidence_type, COUNT(*) n FROM responses x
              JOIN assessments a ON a.id = x.assessment_id WHERE %s AND x.evidence_type IS NOT NULL GROUP BY 1""" % w, p)}
    # 8.2 / V3.1 8.3 value creation: the P6 indicator + outcomes claimed (outcomes are claims, not proven benefits)
    vc = rows(con, """SELECT AVG(t.value_creation) AS avg, COUNT(t.value_creation) AS n FROM assessments a
                      JOIN talent_scores t ON t.assessment_id = a.id WHERE %s AND a.reviewer_type = 'MANAGER'""" % w, p)[0]
    outcomes = Counter()
    for r in rows(con, "SELECT a.value_outcome AS o FROM assessments a WHERE %s AND a.value_outcome IS NOT NULL" % w, p):
        outcomes[r["o"]] += 1
    ev_out = {r["evidence_outcome"]: r["n"] for r in rows(con, """SELECT x.evidence_outcome, COUNT(*) n FROM responses x
              JOIN assessments a ON a.id = x.assessment_id WHERE %s AND x.evidence_outcome IS NOT NULL
              AND x.question_code IN ('P6') GROUP BY 1""" % w, p)}
    # 8.3 talent multiplication: documented result / sustained impact of developing others (A8)
    mult = rows(con, """SELECT a.employee_id, e.full_name, MAX(CASE x.evidence_level WHEN 'SUSTAINED' THEN 2 WHEN 'RESULT' THEN 1 ELSE 0 END) AS lvl
                        FROM responses x JOIN assessments a ON a.id = x.assessment_id JOIN employees e ON e.id = a.employee_id
                        WHERE %s AND a.reviewer_type <> 'SELF' AND (x.question_code = 'A8' OR x.evidence_action = 'DEVELOPING')
                        AND x.evidence_level IN ('RESULT','SUSTAINED') GROUP BY a.employee_id ORDER BY lvl DESC, e.full_name""" % w, p)
    # 8.4 sustainable improvements: sustained-impact evidence, or a development priority verified as sustained
    sus = rows(con, """SELECT DISTINCT a.employee_id, e.full_name FROM responses x JOIN assessments a ON a.id = x.assessment_id
                       JOIN employees e ON e.id = a.employee_id
                       WHERE %s AND a.reviewer_type <> 'SELF' AND x.evidence_level = 'SUSTAINED' ORDER BY e.full_name""" % w, p)
    # plans: filtered by the plan's employee scope / org filters (current org), cycle = the plan's cycle
    pw = [scope_frag.replace("a.employee_id", "p.employee_id"), "p.approval = 'APPROVED'"]
    pp = list(scope_params)
    for k in ("outlet_id", "department_id", "position_code"):
        v = (q.get(k) or [""])[0]
        if v:
            pw.append("e.%s = ?" % k)
            pp.append(v)
    plans = rows(con, """SELECT p.*, e.full_name FROM development_plans p JOIN employees e ON e.id = p.employee_id
                         WHERE %s""" % " AND ".join(pw), pp)
    eff = {"plans": len(plans),
           "started": sum(x["progress"] in ("IN_PROGRESS", "DONE", "FURTHER_IMPROVEMENT") for x in plans),
           "completed": sum(x["progress"] == "DONE" for x in plans),
           "achieved": sum(x["verification"] in ("ACHIEVED", "SUSTAINED") for x in plans),
           "sustained": sum(x["verification"] == "SUSTAINED" for x in plans),
           "verification": Counter(x["verification"] for x in plans if x["verification"]),
           "progress": Counter(x["progress"] for x in plans)}
    sus_ids = {r["employee_id"] for r in sus}
    for x in plans:
        if x["verification"] == "SUSTAINED" and x["employee_id"] not in sus_ids:
            sus.append({"employee_id": x["employee_id"], "full_name": x["full_name"]})
            sus_ids.add(x["employee_id"])
    # V3.1 8.1 Three Happiness contribution (development plans)
    th = OrderedDict((a, {"n": 0, "components": OrderedDict((c, 0) for c in cs)}) for a, cs in growth.THREE_HAPPINESS)
    for x in plans:
        if x["contribution_area"] in th:
            th[x["contribution_area"]]["n"] += 1
            if x["contribution_component"] in th[x["contribution_area"]]["components"]:
                th[x["contribution_area"]]["components"][x["contribution_component"]] += 1
    vc_plans = [x for x in plans if "P05" in (x["strength"], x["development_area"])]
    # 8.6 confidence (official result per employee in the cycle)
    conf = Counter()
    low = []
    if cycle_id:
        ids = [r["employee_id"] for r in rows(con, """SELECT DISTINCT a.employee_id FROM assessments a
                                                        WHERE %s AND a.reviewer_type = 'MANAGER'""" % w, p)]
        for i in ids:
            c = workflow.confidence(con, cycle_id, i)
            conf[c["level"]] += 1
            if c["needs_review"]:
                low.append(i)
    names = {r["id"]: r["full_name"] for r in rows(con, "SELECT id, full_name FROM employees WHERE id IN (%s)"
                                                   % ",".join(str(int(i)) for i in low[:50] or [0]))}
    # V3.1 8.4 一专多能: the A9/A10 indicator by cycle (talent data) + skill progress (aggregated 3.0 data, min group)
    mm = rows(con, """SELECT c.year, c.period, AVG(t.master_many) AS avg, COUNT(t.master_many) AS n FROM assessments a
                      JOIN talent_scores t ON t.assessment_id = a.id JOIN review_cycles c ON c.id = a.cycle_id
                      WHERE %s AND a.reviewer_type = 'MANAGER' AND t.master_many IS NOT NULL
                      GROUP BY c.id ORDER BY c.start_date""" % _where(scope_frag, scope_params, q, None)[0],
              _where(scope_frag, scope_params, q, None)[1])
    skills = None
    if happiness_ok:
        sp = rows(con, """SELECT s.progress, COUNT(*) n, COUNT(DISTINCT a.employee_id) AS people FROM growth_skills s
                          JOIN assessments a ON a.id = s.assessment_id WHERE %s AND a.reviewer_type = 'SELF'
                          GROUP BY 1""" % w, p)
        core = rows(con, """SELECT g.core_progress AS progress, COUNT(*) n FROM growth_profiles g
                            JOIN assessments a ON a.id = g.assessment_id WHERE %s AND a.reviewer_type = 'SELF'
                            AND g.core_skill IS NOT NULL GROUP BY 1""" % w, p)
        people = sum(r["n"] for r in core)
        skills = {"suppressed": people < min_group, "people": people,
                  "core_progress": {} if people < min_group else {r["progress"] or "NONE": r["n"] for r in core},
                  "skill_progress": {} if people < min_group else {r["progress"] or "NONE": r["n"] for r in sp}}
    return {
        "cycle_id": cycle_id,
        "coverage": {"assessments": cov["n"], "with_evidence": cov["with_ev"],
                     "pct": round(100 * cov["with_ev"] / cov["n"]) if cov["n"] else None,
                     "levels": {k: lv.get(k, 0) for k in qn.EVIDENCE_LEVELS}, "sources": src},
        "value_creation": {"avg": round(vc["avg"], 2) if vc["avg"] is not None else None, "n": vc["n"],
                           "outcomes": {k: outcomes.get(k, 0) for k in qn.VALUE_OUTCOMES},
                           "evidence_outcomes": ev_out,
                           "plans": len(vc_plans), "plans_done": sum(x["progress"] == "DONE" for x in vc_plans)},
        "multiplication": mult[:50], "multiplication_n": len(mult),
        "sustained": sus[:50], "sustained_n": len(sus),
        "effectiveness": eff,
        "three_happiness": [{"code": a, "n": v["n"], "components": [{"code": c, "n": n} for c, n in v["components"].items()]}
                            for a, v in th.items()],
        "confidence": {k: conf.get(k, 0) for k in ("HIGH", "MEDIUM", "LOW", "INSUFFICIENT")},
        "needs_review": [{"employee_id": i, "full_name": names.get(i)} for i in low[:50]],
        "master_many": [{"bucket": "%d %s" % (r["year"], r["period"]), "avg": round(r["avg"], 2), "n": r["n"]} for r in mm],
        "skills": skills,
        "provisional_confidence": True,
    }
