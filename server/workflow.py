"""V3.0 assessment workflow: assignments, drafts, submission, reopening, results release, the manager's
team view, development plans, calibration and the provisional confidence indicator.

Everything here is checked on the server: an assessment can only be started or submitted for an
assignment (reviewers row) that belongs to the signed-in person, in an open cycle.
"""
import json

import access
import assessments
import audit
import growth
import orgchart
import perms
import questionnaire as qn
import scoring
import three_sixty
from db import now, one, rows
from router import HttpError, int_arg, need, route


# ================================================================ assignments
def generate_assignments(con, cycle_id, actor_user_id, peers=True):
    """Standard assignments for every active employee: Self, Manager (their manager), and, when a team has
    several members, up to 2 peers and up to 2 direct reports (upward review). Existing rows are kept."""
    emps = rows(con, "SELECT id, manager_id, outlet_id, department_id FROM employees WHERE status = 'ACTIVE' ORDER BY id")
    by_mgr = {}
    for e in emps:
        by_mgr.setdefault(e["manager_id"], []).append(e)
    n = 0
    def add(emp_id, reviewer_id, kind):
        nonlocal n
        cur = con.execute("""INSERT OR IGNORE INTO reviewers(cycle_id, employee_id, reviewer_employee_id, reviewer_type,
                             status, assigned_by, assigned_at) VALUES (?,?,?,?, 'PENDING', ?, ?)""",
                          (cycle_id, emp_id, reviewer_id, kind, actor_user_id, now()))
        n += cur.rowcount
    for e in emps:
        add(e["id"], e["id"], "SELF")
        if e["manager_id"]:
            add(e["id"], e["manager_id"], "MANAGER")
        if peers:
            mates = [m for m in by_mgr.get(e["manager_id"], []) if m["id"] != e["id"]] if e["manager_id"] else []
            for m in mates[:2]:
                add(e["id"], m["id"], "PEER")
            for r in by_mgr.get(e["id"], [])[:2]:
                add(e["id"], r["id"], "DIRECT_REPORT")
    return n


def _assignment(con, rid):
    return one(con, """SELECT r.*, c.year, c.period, c.status AS cycle_status, c.start_date, c.end_date, c.results_released,
                       e.full_name AS employee_name, e.employee_no, e.position_code, e.job_title, e.outlet_id,
                       e.department_id, o.name AS outlet_name, d.code AS department_code,
                       (SELECT 1 FROM assessment_drafts x WHERE x.reviewer_id = r.id) AS has_draft
                       FROM reviewers r JOIN review_cycles c ON c.id = r.cycle_id
                       JOIN employees e ON e.id = r.employee_id JOIN outlets o ON o.id = e.outlet_id
                       JOIN departments d ON d.id = e.department_id WHERE r.id = ?""", (rid,))


def _mine(con, user, rid):
    a = _assignment(con, rid)
    if not a or a["reviewer_employee_id"] != user["employee_id"]:
        raise HttpError(404, "not_found")      # never reveal other people's assignments (no URL tampering)
    return a


def _open(a):
    if a["cycle_status"] != "OPEN":
        raise HttpError(409, "cycle_closed")
    if a["status"] != "PENDING":
        raise HttpError(409, "already_submitted")


def task_view(con, a):
    """What the assessment wizard needs. No scores, no Nine-Box: results appear only after submission."""
    rs = qn.role_set(a["position_code"], a["job_title"])
    out = {k: a[k] for k in ("id", "cycle_id", "year", "period", "employee_id", "employee_name", "employee_no",
                             "position_code", "job_title", "outlet_name", "department_code", "reviewer_type",
                             "status", "assessment_id", "reopen_reason", "end_date")}
    out["role_set"] = rs
    out["sections"] = [{"code": c, "layer": "2.0" if c.startswith("ROLE_") else "1.0", "questions": qn.QUESTIONS[c]}
                       for c in qn.sections_for(a["position_code"], a["job_title"])]
    out["growth"] = a["reviewer_type"] == "SELF"     # 3.0 Personal Happiness & Growth: Self only
    out["role_focus"] = qn.role_focus(a["position_code"], a["job_title"])   # V3.2 4: guidance only
    # V3.2 6: the manager sees the previous development priorities to verify (approved plans of earlier cycles)
    out["previous_plans"] = previous_plans(con, a["employee_id"], a["cycle_id"]) if a["reviewer_type"] == "MANAGER" else []
    d = one(con, "SELECT payload_json, updated_at FROM assessment_drafts WHERE reviewer_id = ?", (a["id"],))
    out["draft"] = json.loads(d["payload_json"]) if d else None
    out["draft_saved_at"] = d["updated_at"] if d else None
    return out


def competency_score(con, assessment_id, comp):
    """Average of the items behind a competency (N/O excluded) in one assessment. A display aid only."""
    items = qn.COMPETENCY_ITEMS.get(comp or "")
    if not items or not assessment_id:
        return None
    r = one(con, "SELECT AVG(rating_value) AS v FROM responses WHERE assessment_id = ? AND rating_value IS NOT NULL "
                 "AND question_code IN (%s)" % ",".join("?" * len(items)), [assessment_id] + items)
    return round(r["v"], 2) if r and r["v"] is not None else None


def previous_plans(con, eid, cycle_id):
    plans = rows(con, """SELECT p.id, p.cycle_id, c.year, c.period, p.development_area, p.action, p.progress, p.follow_up,
                         p.contribution_area, p.contribution_component, p.verification, p.verification_note,
                         p.verified_cycle_id, p.target_date
                         FROM development_plans p JOIN review_cycles c ON c.id = p.cycle_id
                         WHERE p.employee_id = ? AND p.cycle_id <> ? AND p.approval = 'APPROVED'
                         ORDER BY c.start_date DESC, p.id DESC LIMIT 3""", (eid, cycle_id))
    for p in plans:
        off = one(con, "SELECT assessment_id FROM v_official_results WHERE cycle_id = ? AND employee_id = ?", (p["cycle_id"], eid))
        p["previous_score"] = competency_score(con, off and off["assessment_id"], p["development_area"])
        p["items"] = qn.COMPETENCY_ITEMS.get(p["development_area"] or "", [])
    return plans


@route("GET", "/api/my/tasks")
def my_tasks(con, user, q, body, args):
    data = rows(con, """SELECT r.id, r.cycle_id, c.year, c.period, c.status AS cycle_status, c.end_date, r.status,
                        r.reviewer_type, r.employee_id, e.full_name AS employee_name, e.position_code, e.job_title,
                        r.assessment_id, r.reopen_reason, r.reminded_at,
                        (SELECT 1 FROM assessment_drafts x WHERE x.reviewer_id = r.id) AS has_draft
                        FROM reviewers r JOIN review_cycles c ON c.id = r.cycle_id JOIN employees e ON e.id = r.employee_id
                        WHERE r.reviewer_employee_id = ? ORDER BY c.start_date DESC,
                        CASE r.reviewer_type WHEN 'SELF' THEN 1 WHEN 'MANAGER' THEN 2 WHEN 'PEER' THEN 3 ELSE 4 END,
                        e.full_name""", (user["employee_id"],))
    return {"pending": [t for t in data if t["status"] == "PENDING" and t["cycle_status"] == "OPEN"],
            "completed": [t for t in data if t["status"] == "COMPLETED"]}


@route("GET", "/api/my/tasks/:id")
def my_task(con, user, q, body, args):
    return task_view(con, _mine(con, user, int(args["id"])))


@route("PUT", "/api/my/tasks/:id/draft")
def save_draft(con, user, q, body, args):
    a = _mine(con, user, int(args["id"]))
    _open(a)
    keep = {k: body.get(k) for k in ("answers", "evidence", "growth", "biggest_strength", "biggest_development",
                                      "outstanding_example", "development_example", "value_outcome", "value_evidence")
            if body.get(k) is not None}
    raw = json.dumps(keep, ensure_ascii=False)
    if len(raw) > 60000:
        raise HttpError(400, "too_large")
    con.execute("""INSERT INTO assessment_drafts(reviewer_id, payload_json, updated_at) VALUES (?,?,?)
                   ON CONFLICT(reviewer_id) DO UPDATE SET payload_json = excluded.payload_json, updated_at = excluded.updated_at""",
                (a["id"], raw, now()))
    con.commit()
    return {"ok": True, "saved_at": now()}


@route("POST", "/api/my/tasks/:id/submit")
def submit_task(con, user, q, body, args):
    a = _mine(con, user, int(args["id"]))
    _open(a)
    emp = one(con, "SELECT * FROM employees WHERE id = ?", (a["employee_id"],))
    if a["reviewer_type"] not in ("SELF", "PEER") and a["reviewer_type"] not in access.allowed_reviewer_types(con, user, emp):
        raise HttpError(403, "reviewer_type_not_allowed")   # e.g. reporting line changed after assignment
    payload = {k: body.get(k) for k in ("answers", "evidence", "growth", "biggest_strength", "biggest_development",
                                        "outstanding_example", "development_example", "value_outcome", "value_evidence")}
    payload.update({"employee_id": emp["id"], "outlet_id": emp["outlet_id"], "department_id": emp["department_id"],
                    "position_code": emp["position_code"], "reviewer_type": a["reviewer_type"],
                    "year": a["year"], "period": a["period"]})
    if a["reviewer_type"] != "SELF":
        payload["growth"] = None
    try:
        aid = assessments.save(con, payload, user["employee_id"], user["id"], supersedes=a["assessment_id"])
    except assessments.ValidationError as e:
        con.rollback()
        raise HttpError(400, "validation", {"errors": e.errors})
    con.execute("UPDATE reviewers SET status = 'COMPLETED', assessment_id = ? WHERE id = ?", (aid, a["id"]))
    con.execute("DELETE FROM assessment_drafts WHERE reviewer_id = ?", (a["id"],))
    audit.log(con, user["id"], "ASSESSMENT_SUBMITTED", "assessment", aid,
              {"assignment": a["id"], "employee_id": emp["id"], "reviewer_type": a["reviewer_type"],
               "replaces": a["assessment_id"]})
    con.commit()
    return {"id": aid}


def reopen(con, actor, rid, reason):
    a = _assignment(con, rid)
    if not a:
        raise HttpError(404, "not_found")
    if a["status"] != "COMPLETED":
        raise HttpError(409, "not_submitted")
    if a["cycle_status"] != "OPEN":
        raise HttpError(409, "cycle_closed")
    reason = (reason or "").strip()
    if not reason or len(reason) > 200:
        raise HttpError(400, "validation", {"errors": {"reason": "required"}})
    # The submitted assessment stays stored; the next submission replaces it (superseded_by), history intact
    con.execute("""UPDATE reviewers SET status = 'PENDING', reopen_reason = ?, reopened_by = ?, reopened_at = ?
                   WHERE id = ?""", (reason, actor, now(), rid))
    con.execute("INSERT INTO assessment_history(assessment_id, action, user_id, at, payload_json) VALUES (?,?,?,?,?)",
                (a["assessment_id"], "REOPENED", actor, now(), json.dumps({"reason": reason})))
    audit.log(con, actor, "ASSESSMENT_REOPENED", "assessment", a["assessment_id"], {"assignment": rid, "reason": reason})


# ================================================================ results release
def released(con, cycle_id):
    r = one(con, "SELECT results_released FROM review_cycles WHERE id = ?", (cycle_id,))
    return bool(r and r["results_released"])


def released_cycle_ids(con):
    return {r["id"] for r in rows(con, "SELECT id FROM review_cycles WHERE results_released = 1")}


def sees_unreleased(con, user):
    """HQ-level reviewers (VIEW_ORG) see results before release; everyone else only released cycles."""
    return perms.has(con, user, "VIEW_ORG")


# ================================================================ employee home
@route("GET", "/api/my/summary")
def my_summary(con, user, q, body, args):
    import growth
    me = user["employee_id"]
    tasks = my_tasks(con, user, q, body, args)
    rel = released_cycle_ids(con)
    results = rows(con, """SELECT f.cycle_id, c.year, c.period, f.mindset, f.passion, f.ability, f.box_code
                           FROM v_official_results f JOIN review_cycles c ON c.id = f.cycle_id
                           WHERE f.employee_id = ? ORDER BY c.start_date""", (me,))
    results = [r for r in results if r["cycle_id"] in rel]
    for r in results:
        r["final_box"] = final_box(con, r["cycle_id"], me)
    plans = rows(con, """SELECT p.*, c.year, c.period, r.full_name AS responsible_name FROM development_plans p
                         JOIN review_cycles c ON c.id = p.cycle_id LEFT JOIN employees r ON r.id = p.responsible_employee_id
                         WHERE p.employee_id = ? AND p.approval = 'APPROVED' ORDER BY p.id DESC""", (me,))
    g = growth.latest_for_employee(con, me)
    return {"pending": tasks["pending"], "completed_n": len(tasks["completed"]),
            "reminders": [t for t in tasks["pending"] if t["reminded_at"]],
            "results": results, "development": plans,
            "growth": {"level": g and g.get("current_level"), "target": g and g.get("target_level"),
                       "year": g and g["year"], "period": g and g["period"]} if g else None}


@route("GET", "/api/my/history")
def my_history(con, user, q, body, args):
    """My own assessments (always) and others' assessments of me (only once results are released).
    Peer and direct-report reviewers stay anonymous when the setting says so."""
    import settings
    me = user["employee_id"]
    rel = released_cycle_ids(con)
    anon = settings.anonymous_groups(con)
    data = rows(con, """SELECT a.id, a.cycle_id, c.year, c.period, a.employee_id, e.full_name AS employee_name,
                        a.reviewer_employee_id, r.full_name AS reviewer_name, a.reviewer_type, a.submitted_at,
                        a.superseded_by, a.questionnaire_version, t.mindset, t.passion, t.ability
                        FROM assessments a JOIN review_cycles c ON c.id = a.cycle_id
                        JOIN employees e ON e.id = a.employee_id JOIN employees r ON r.id = a.reviewer_employee_id
                        LEFT JOIN talent_scores t ON t.assessment_id = a.id
                        WHERE a.status = 'SUBMITTED' AND (a.reviewer_employee_id = ? OR a.employee_id = ?)
                        ORDER BY c.start_date DESC, a.id DESC""", (me, me))
    out = {"given": [], "received": []}
    for a in data:
        if a["reviewer_employee_id"] == me:
            out["given"].append(a)
        elif a["cycle_id"] in rel and not a["superseded_by"]:
            if a["reviewer_type"] in anon:
                a["reviewer_name"] = None
                a["reviewer_employee_id"] = None
            out["received"].append(a)
    return out


# ================================================================ manager: my team
@route("GET", "/api/my/team")
def my_team(con, user, q, body, args):
    """Direct reports with their released outcomes and approved development plans (V3.0 section 5)."""
    ids = orgchart.direct_reports(con, user["employee_id"])
    if not ids:
        return {"members": []}
    rel = released_cycle_ids(con)
    see_all = sees_unreleased(con, user)
    members = rows(con, """SELECT e.id, e.full_name, e.employee_no, e.position_code, e.job_title, o.name AS outlet_name
                           FROM employees e JOIN outlets o ON o.id = e.outlet_id
                           WHERE e.id IN (%s) AND e.status = 'ACTIVE' ORDER BY e.full_name""" % ",".join("?" * len(ids)),
                   list(ids))
    for m in members:
        res = rows(con, """SELECT f.cycle_id, c.year, c.period, f.mindset, f.passion, f.ability, f.box_code
                           FROM v_official_results f JOIN review_cycles c ON c.id = f.cycle_id
                           WHERE f.employee_id = ? ORDER BY c.start_date DESC""", (m["id"],))
        res = [r for r in res if see_all or r["cycle_id"] in rel]
        m["latest"] = res[0] if res else None
        if m["latest"]:
            m["latest"]["final_box"] = final_box(con, m["latest"]["cycle_id"], m["id"])
            m["latest"]["proposed_box"] = proposed_box(con, m["latest"]["cycle_id"], m["id"])
        m["plans"] = rows(con, """SELECT id, action, strength, development_area, progress, approval, target_date, follow_up,
                                  contribution_area, contribution_component, value_outcome, verification
                                  FROM development_plans WHERE employee_id = ? ORDER BY id DESC""", (m["id"],))
    return {"members": members}


# ================================================================ development plans
PROGRESS = growth.DEV_PROGRESS          # 未开始 / 进行中 / 已完成 / 需要进一步改善 (ON_HOLD: older plans only)
VERIFICATION = ["NOT_STARTED", "NO_IMPROVEMENT", "PARTIAL", "ACHIEVED", "SUSTAINED"]


def _plan_fields(body, errs):
    """V3.1 Three Happiness contribution + value-creation outcome. Never used by any score."""
    out = {}
    area, comp = body.get("contribution_area") or None, body.get("contribution_component") or None
    if area and area not in growth.HAPPINESS_COMPONENTS:
        errs["contribution_area"] = "invalid"
    elif comp and (not area or comp not in growth.HAPPINESS_COMPONENTS[area]):
        errs["contribution_component"] = "invalid"
    out["contribution_area"], out["contribution_component"] = area, comp
    vo = body.get("value_outcome") or None
    if vo and vo not in qn.VALUE_OUTCOMES:
        errs["value_outcome"] = "invalid"
    ve = (body.get("value_evidence") or "").strip()
    if len(ve) > 200:
        errs["value_evidence"] = "too_long"
    strength_p05 = body.get("strength") == "P05"
    out["value_outcome"] = vo if strength_p05 else None
    out["value_evidence"] = (ve or None) if strength_p05 else None
    if body.get("progress") and body["progress"] not in PROGRESS:
        errs["progress"] = "invalid"
    out["progress"] = body.get("progress") or "NOT_STARTED"
    return out


def _plan_snapshot(con, pid, user_id):
    p = one(con, "SELECT * FROM development_plans WHERE id = ?", (pid,))
    con.execute("INSERT INTO development_history(plan_id, at, user_id, snapshot_json) VALUES (?,?,?,?)",
                (pid, now(), user_id, json.dumps(p, ensure_ascii=False)))


@route("POST", "/api/development")
def add_plan(con, user, q, body, args):
    """A manager recommends a development action for a direct report (status PROPOSED until approved);
    HQ with MANAGE_ASSESSMENTS may add an approved plan for anyone in scope."""
    eid = int(body.get("employee_id") or 0)
    admin = perms.has(con, user, "MANAGE_ASSESSMENTS") and access.in_scope(access.scope_employee_ids(con, user), eid)
    if not admin and eid not in orgchart.direct_reports(con, user["employee_id"]):
        raise HttpError(403, "forbidden")
    action = (body.get("action") or "").strip()
    errs = {}
    if not action or len(action) > 200:
        errs["action"] = "required"
    for f in ("strength", "development_area"):
        if body.get(f) and body[f] not in qn.STRENGTH_OPTIONS:
            errs[f] = "invalid"
    cycle = int(body.get("cycle_id") or 0)
    if not one(con, "SELECT id FROM review_cycles WHERE id = ?", (cycle,)):
        errs["cycle_id"] = "required"
    extra = _plan_fields(body, errs)
    if errs:
        raise HttpError(400, "validation", {"errors": errs})
    pid = con.execute("""INSERT INTO development_plans(employee_id, cycle_id, strength, development_area, action,
                         responsible_employee_id, target_date, progress, approval, created_by, updated_at,
                         contribution_area, contribution_component, value_outcome, value_evidence)
                         VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)""",
                      (eid, cycle, body.get("strength") or None, body.get("development_area") or None, action,
                       int(body.get("responsible_employee_id") or user["employee_id"]), body.get("target_date") or None,
                       extra["progress"], "APPROVED" if admin else "PROPOSED", user["id"], now(),
                       extra["contribution_area"], extra["contribution_component"], extra["value_outcome"],
                       extra["value_evidence"])).lastrowid
    _plan_snapshot(con, pid, user["id"])
    audit.log(con, user["id"], "DEVELOPMENT_UPDATED", "development_plan", pid, {"created": True})
    con.commit()
    return {"id": pid}


@route("PUT", "/api/development/:id")
def update_plan(con, user, q, body, args):
    """Progress / follow-up: the responsible person, the employee's manager or HQ admin.
    Approval: MANAGE_ASSESSMENTS only."""
    p = one(con, "SELECT * FROM development_plans WHERE id = ?", (int(args["id"]),))
    if not p:
        raise HttpError(404, "not_found")
    admin = perms.has(con, user, "MANAGE_ASSESSMENTS") and access.in_scope(access.scope_employee_ids(con, user), p["employee_id"])
    mgr = p["employee_id"] in orgchart.direct_reports(con, user["employee_id"])
    owner = p["responsible_employee_id"] == user["employee_id"]
    if not (admin or mgr or owner):
        raise HttpError(403, "forbidden")
    sets, vals = [], []
    if "progress" in body:
        if body["progress"] not in PROGRESS:
            raise HttpError(400, "validation", {"errors": {"progress": "invalid"}})
        sets.append("progress = ?"); vals.append(body["progress"])
    if "follow_up" in body:
        fu = (body["follow_up"] or "").strip()
        if len(fu) > 200:
            raise HttpError(400, "validation", {"errors": {"follow_up": "too_long"}})
        sets.append("follow_up = ?"); vals.append(fu or None)
    if "approval" in body:
        if not admin or body["approval"] not in ("APPROVED", "REJECTED"):
            raise HttpError(403, "forbidden")
        sets.append("approval = ?"); vals.append(body["approval"])
    if "verification" in body:   # V3.2 6: manager / HQ judgement at the next cycle; history kept in snapshots
        if not (admin or mgr):
            raise HttpError(403, "forbidden")
        v = body["verification"] or None
        note = (body.get("verification_note") or "").strip()
        if (v and v not in VERIFICATION) or len(note) > 200:
            raise HttpError(400, "validation", {"errors": {"verification": "invalid"}})
        sets += ["verification = ?", "verification_note = ?", "verified_cycle_id = ?", "verified_by = ?"]
        vals += [v, note or None, int(body.get("verified_cycle_id") or 0) or None, user["id"]]
    if not sets:
        return {"ok": True}
    con.execute("UPDATE development_plans SET %s, updated_at = ? WHERE id = ?" % ", ".join(sets), vals + [now(), p["id"]])
    _plan_snapshot(con, p["id"], user["id"])
    audit.log(con, user["id"], "DEVELOPMENT_UPDATED", "development_plan", p["id"],
              {k: body[k] for k in ("progress", "follow_up", "approval", "verification", "verification_note") if k in body})
    con.commit()
    return {"ok": True}


@route("GET", "/api/development/:id/history")
def plan_history(con, user, q, body, args):
    p = one(con, "SELECT * FROM development_plans WHERE id = ?", (int(args["id"]),))
    if not p:
        raise HttpError(404, "not_found")
    if not (p["employee_id"] == user["employee_id"] or p["employee_id"] in orgchart.direct_reports(con, user["employee_id"])
            or (perms.has(con, user, "MANAGE_ASSESSMENTS")
                and access.in_scope(access.scope_employee_ids(con, user), p["employee_id"]))):
        raise HttpError(403, "forbidden")
    out = rows(con, "SELECT at, user_id, snapshot_json FROM development_history WHERE plan_id = ? ORDER BY id", (p["id"],))
    for r in out:
        r["snapshot"] = json.loads(r.pop("snapshot_json"))
    return out


# ================================================================ calibration (V3.0 6.4)
def system_box(con, cycle_id, eid):
    r = one(con, "SELECT box_code, assessment_id FROM v_official_results WHERE cycle_id = ? AND employee_id = ?",
            (cycle_id, eid))
    return r


def _latest(con, cycle_id, eid, kind):
    return one(con, """SELECT k.*, e.full_name AS decided_by_name FROM calibrations k
                       LEFT JOIN users u ON u.id = k.decided_by LEFT JOIN employees e ON e.id = u.employee_id
                       WHERE k.cycle_id = ? AND k.employee_id = ? AND k.kind = ? ORDER BY k.id DESC LIMIT 1""",
               (cycle_id, eid, kind))


def final_box(con, cycle_id, eid):
    r = _latest(con, cycle_id, eid, "FINAL")
    return r["box_code"] if r else None


def proposed_box(con, cycle_id, eid):
    r = _latest(con, cycle_id, eid, "MANAGER_PROPOSED")
    return r["box_code"] if r else None


BOXES = ["CORE_TALENT", "POTENTIAL_STOCK", "MAIN_FORCE", "SEEDLING", "RELIABLE_MEMBER", "HIGH_RISK_TALENT",
         "LEARNER", "CLOCK_IN_GROUP", "MISMATCH_TALENT"]


def record_calibration(con, user, cycle_id, eid, kind, box, justification):
    if box not in BOXES:
        raise HttpError(400, "validation", {"errors": {"box_code": "required"}})
    justification = (justification or "").strip()
    if not justification or len(justification) > 500:
        raise HttpError(400, "validation", {"errors": {"justification": "required"}})
    sb = system_box(con, cycle_id, eid)
    if not sb:
        raise HttpError(409, "no_official_result")
    cid = con.execute("""INSERT INTO calibrations(cycle_id, employee_id, kind, system_box, box_code, justification,
                         decided_by, decided_at) VALUES (?,?,?,?,?,?,?,?)""",
                      (cycle_id, eid, kind, sb["box_code"], box, justification, user["id"], now())).lastrowid
    audit.log(con, user["id"], "CALIBRATION",
              "employee", eid, {"cycle_id": cycle_id, "kind": kind, "system_box": sb["box_code"], "box": box,
                                "justification": justification})
    return cid


@route("POST", "/api/calibration/propose")
def propose_box(con, user, q, body, args):
    """Manager recommendation for a direct report. Stored beside the system result; changes neither."""
    eid = int(body.get("employee_id") or 0)
    if eid not in orgchart.direct_reports(con, user["employee_id"]):
        raise HttpError(403, "forbidden")
    cycle = int(body.get("cycle_id") or 0)
    c = one(con, "SELECT status FROM review_cycles WHERE id = ?", (cycle,))
    if not c:
        raise HttpError(400, "validation", {"errors": {"cycle_id": "required"}})
    record_calibration(con, user, cycle, eid, "MANAGER_PROPOSED", body.get("box_code"), body.get("justification"))
    con.commit()
    return {"ok": True}


def calibration_case(con, cycle_id, eid, viewer_employee_id):
    """Everything a calibration decision needs (V3.0 6.4) — originals are shown, never changed."""
    import settings
    anon = settings.anonymous_groups(con)
    originals = rows(con, """SELECT a.id, a.reviewer_type, a.reviewer_employee_id, r.full_name AS reviewer_name,
                             a.submitted_at, a.questionnaire_version, a.superseded_by, t.mindset, t.passion, t.ability, t.a8,
                             n.box_code, rs.score AS role_score, rs.role_set
                             FROM assessments a JOIN employees r ON r.id = a.reviewer_employee_id
                             LEFT JOIN talent_scores t ON t.assessment_id = a.id
                             LEFT JOIN nine_box_results n ON n.assessment_id = a.id
                             LEFT JOIN role_scores rs ON rs.assessment_id = a.id
                             WHERE a.employee_id = ? AND a.cycle_id = ? AND a.status = 'SUBMITTED'
                             ORDER BY a.id""", (eid, cycle_id))
    ids = [o["id"] for o in originals]
    evidence = rows(con, """SELECT x.assessment_id, x.question_code, x.rating_code, x.evidence_type, x.evidence_note,
                            x.evidence_level, x.evidence_action, x.evidence_outcome
                            FROM responses x WHERE (x.evidence_type IS NOT NULL OR x.evidence_note IS NOT NULL
                              OR x.evidence_level IS NOT NULL OR x.evidence_action IS NOT NULL OR x.evidence_outcome IS NOT NULL)
                            AND x.assessment_id IN (%s)
                            ORDER BY x.assessment_id, x.question_code""" % (",".join("?" * len(ids)) or "NULL"), ids)
    for o in originals:   # calibration panels see reviewer names except anonymous groups
        if o["reviewer_type"] in anon:
            o["reviewer_name"] = None
            o["reviewer_employee_id"] = None
    rep = three_sixty.build_report(con, eid, cycle_id, viewer_employee_id)
    sb = system_box(con, cycle_id, eid)
    hist = rows(con, """SELECT k.id, k.kind, k.system_box, k.box_code, k.justification, k.decided_at,
                        e.full_name AS decided_by_name FROM calibrations k LEFT JOIN users u ON u.id = k.decided_by
                        LEFT JOIN employees e ON e.id = u.employee_id
                        WHERE k.cycle_id = ? AND k.employee_id = ? ORDER BY k.id""", (cycle_id, eid))
    return {"originals": originals, "evidence": evidence,
            "group_counts": rep.get("group_counts"), "talent": rep.get("talent"), "role": rep.get("role"),
            "pairwise": rep.get("pairwise"),
            "system_box": sb and sb["box_code"], "proposed_box": proposed_box(con, cycle_id, eid),
            "final_box": final_box(con, cycle_id, eid), "decisions": hist,
            "confidence": confidence(con, cycle_id, eid),
            # Core Talent rule item (A9 in the 21-question set, A8 in V3.0): checked here by the panel
            "core_dev_item": {"code": scoring.CORE_DEV_ITEM, "min": scoring.CORE_MIN_DEV_ITEM}}


# ================================================================ assessment confidence (V3.0 6.3, V3.2 5) — PROVISIONAL
# 评估可信程度. Not an accuracy percentage. Until HQ approves a method, the indicators are shown and the
# overall level is labelled provisional. Indicators (each 0-1):
#   completeness        observable questions answered (not N/O) in the official manager assessment
#   evidence            share of 1 and 5 ratings (all raters) that carry any evidence field
#   direct_observation  share of evidenced items whose source is Direct Observation (None when no evidence)
#   observability       rater groups (self / manager / peer / direct report) that submitted
#   agreement           manager vs other 360 groups alignment, if any comparison exists
#   calibration         1 when a final calibrated decision exists, else 0.5
# High >= 0.75, Medium >= 0.5, else Low. INSUFFICIENT: no official assessment or under half the questions rated.
# Low / Insufficient are flagged for more evidence or management review. Never changes the Nine-Box.
CONF_HIGH, CONF_MED, CONF_MIN_COMPLETE = 0.75, 0.5, 0.5
_EVIDENCED = """(x.evidence_type IS NOT NULL OR x.evidence_note IS NOT NULL OR x.evidence_level IS NOT NULL
                 OR x.evidence_action IS NOT NULL OR x.evidence_outcome IS NOT NULL)"""


def confidence(con, cycle_id, eid):
    off = one(con, "SELECT assessment_id FROM v_official_results WHERE cycle_id = ? AND employee_id = ?", (cycle_id, eid))
    if not off:
        return {"level": "INSUFFICIENT", "provisional": True, "factors": {}, "needs_review": True}
    resp = rows(con, "SELECT rating_code FROM responses WHERE assessment_id = ?", (off["assessment_id"],))
    completeness = sum(r["rating_code"] != "NO" for r in resp) / len(resp) if resp else 0
    groups = {r["reviewer_type"] for r in rows(con, """SELECT DISTINCT reviewer_type FROM assessments
              WHERE employee_id = ? AND cycle_id = ? AND status = 'SUBMITTED' AND superseded_by IS NULL""", (eid, cycle_id))}
    observability = len(groups) / 4
    live = """JOIN assessments a ON a.id = x.assessment_id
              WHERE a.employee_id = ? AND a.cycle_id = ? AND a.status = 'SUBMITTED' AND a.superseded_by IS NULL"""
    ex = one(con, "SELECT COUNT(*) AS n, SUM(%s) AS ev FROM responses x %s AND x.rating_code IN ('1','5')" % (_EVIDENCED, live),
             (eid, cycle_id))
    evidence = (ex["ev"] or 0) / ex["n"] if ex["n"] else 1.0
    do = one(con, "SELECT SUM(%s) AS n, SUM(x.evidence_type = 'DIRECT_OBSERVATION') AS d FROM responses x %s" % (_EVIDENCED, live),
             (eid, cycle_id))
    direct = (do["d"] or 0) / do["n"] if do["n"] else None
    agreement = None
    try:
        rep = three_sixty.build_report(con, eid, cycle_id, None)
        al = [p["score"] for p in (rep.get("pairwise") or []) if "MANAGER" in (p.get("a"), p.get("b"))
              and p.get("score") is not None]
        agreement = sum(al) / len(al) / 100 if al else None
    except Exception:   # pragma: no cover - confidence must never break a page
        agreement = None
    calibration = 1.0 if final_box(con, cycle_id, eid) else 0.5
    f = {"completeness": round(completeness, 2), "evidence": round(evidence, 2),
         "direct_observation": None if direct is None else round(direct, 2), "observability": round(observability, 2),
         "agreement": None if agreement is None else round(agreement, 2), "calibration": calibration}
    if completeness < CONF_MIN_COMPLETE:
        return {"level": "INSUFFICIENT", "provisional": True, "factors": f, "needs_review": True}
    vals = [v for v in f.values() if v is not None]
    score = sum(vals) / len(vals)
    lvl = "HIGH" if score >= CONF_HIGH else "MEDIUM" if score >= CONF_MED else "LOW"
    return {"level": lvl, "provisional": True, "factors": f, "needs_review": lvl == "LOW"}
