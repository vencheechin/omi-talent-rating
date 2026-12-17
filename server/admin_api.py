"""V3.0 Admin Portal API (/api/admin/*). Every handler checks a capability on the server and limits
data to the caller's scope; the Admin Portal navigation is only a convenience on top of this."""
import base64
import csv
import io
import json

import access
import audit
import orgchart
import perms
import questionnaire as qn
import scoring
import workflow
import xlsx
from db import now, one, rows
from router import HttpError, int_arg, need, route

MIN_GROUP = 3        # culture analytics: fewer submitted results than this -> "Insufficient Data"


# ---------------------------------------------------------------- helpers
def _scope(con, user):
    return access.scope_employee_ids(con, user)


def _cycle(con, q):
    c = int_arg(q, "cycle_id")
    if c:
        if not one(con, "SELECT id FROM review_cycles WHERE id = ?", (c,)):
            raise HttpError(404, "not_found")
        return c
    r = one(con, """SELECT c.id FROM review_cycles c WHERE EXISTS (SELECT 1 FROM assessments a WHERE a.cycle_id = c.id)
                    ORDER BY c.start_date DESC LIMIT 1""") or one(con, "SELECT id FROM review_cycles ORDER BY start_date DESC LIMIT 1")
    if not r:
        raise HttpError(404, "no_cycles")
    return r["id"]


def _filters(q, cols):
    """Standard filters -> SQL. cols maps filter name to a column (only the filters a view supports)."""
    where, params = [], []
    for k, col in cols.items():
        v = (q.get(k) or [""])[0]
        if v:
            where.append("%s = ?" % col)
            params.append(int(v) if k.endswith("_id") else v)
    return where, params


RESULT_COLS = {"outlet_id": "f.outlet_id", "department_id": "f.department_id", "country_code": "f.country_code",
               "position_code": "f.position_code"}
EMP_COLS = {"outlet_id": "e.outlet_id", "department_id": "e.department_id", "country_code": "o.country_code",
            "position_code": "e.position_code"}


def _scoped(con, user, col, where, params):
    frag, p = access.scope_sql(_scope(con, user), col)
    return where + [frag], params + list(p)


def _official(con, user, q, cycle_id):
    where, params = _filters(q, RESULT_COLS)
    where, params = _scoped(con, user, "f.employee_id", where + ["f.cycle_id = ?"], params + [cycle_id])
    return rows(con, """SELECT f.*, e.full_name, e.employee_no FROM v_official_results f
                        JOIN employees e ON e.id = f.employee_id WHERE %s ORDER BY e.full_name""" % " AND ".join(where), params)


# ================================================================ 3.1 dashboard
@route("GET", "/api/admin/overview")
def overview(con, user, q, body, args):
    need(con, user, "ADMIN_PORTAL")
    cycle = _cycle(con, q)
    ew, ep = _filters(q, EMP_COLS)
    ew, ep = _scoped(con, user, "e.id", ew + ["e.status = 'ACTIVE'"], ep)
    total = one(con, "SELECT COUNT(*) AS n FROM employees e JOIN outlets o ON o.id = e.outlet_id WHERE %s"
                % " AND ".join(ew), ep)["n"]
    rw, rp = list(ew), list(ep)
    rt = (q.get("reviewer_type") or [""])[0]
    if rt:
        rw.append("r.reviewer_type = ?")
        rp.append(rt)
    asg = one(con, """SELECT COUNT(*) AS n, SUM(r.status = 'COMPLETED') AS done, SUM(r.status = 'PENDING') AS pending
                      FROM reviewers r JOIN employees e ON e.id = r.employee_id JOIN outlets o ON o.id = e.outlet_id
                      WHERE r.cycle_id = ? AND %s""" % " AND ".join(rw), [cycle] + rp)
    res = _official(con, user, q, cycle)
    final = {r["employee_id"]: workflow.final_box(con, cycle, r["employee_id"]) for r in res}
    dist, dist_final = {}, {}
    for r in res:
        if r["box_code"]:
            dist[r["box_code"]] = dist.get(r["box_code"], 0) + 1
        fb = final[r["employee_id"]]
        if fb:
            dist_final[fb] = dist_final.get(fb, 0) + 1
    def avg(k):
        v = [r[k] for r in res if r[k] is not None]
        return round(sum(v) / len(v), 2) if v else None
    ids = [r["assessment_id"] for r in res]
    marks = ",".join("?" * len(ids)) or "NULL"
    cult = rows(con, "SELECT dimension, AVG(score) AS s, COUNT(score) AS n FROM culture_scores WHERE assessment_id IN (%s) "
                     "GROUP BY dimension" % marks, ids)
    answered = one(con, "SELECT COUNT(*) AS n, SUM(rating_code != 'NO') AS rated FROM responses WHERE assessment_id IN (%s)"
                   % marks, ids)
    c = one(con, "SELECT * FROM review_cycles WHERE id = ?", (cycle,))
    return {
        "cycle": c, "total_employees": total,
        "assignments": {"total": asg["n"] or 0, "completed": asg["done"] or 0, "pending": asg["pending"] or 0},
        "results": len(res), "awaiting_calibration": sum(1 for r in res if not final[r["employee_id"]]),
        "calibrated": sum(1 for r in res if final[r["employee_id"]]),
        "nine_box": dist, "nine_box_final": dist_final,
        "averages": {"mindset": avg("mindset"), "passion": avg("passion"), "ability": avg("ability")},
        "culture": {r["dimension"]: round(r["s"], 2) if r["s"] is not None else None for r in cult},
        "culture_n": len(ids),
        "completeness": {
            "assignments_pct": round(100 * (asg["done"] or 0) / asg["n"]) if asg["n"] else None,
            "answers_rated_pct": round(100 * (answered["rated"] or 0) / answered["n"]) if answered["n"] else None,
            "results_pct": round(100 * len(res) / total) if total else None},
    }


# ================================================================ 3.2 employees
EMP_FIELDS = ("full_name", "outlet_id", "department_id", "position_code", "job_title", "manager_id", "hire_date", "status")


@route("GET", "/api/admin/employees")
def emp_list(con, user, q, body, args):
    need(con, user, "ADMIN_PORTAL")
    where, params = _filters(q, EMP_COLS)
    st = (q.get("status") or [""])[0]
    if st in ("ACTIVE", "INACTIVE"):
        where.append("e.status = ?")
        params.append(st)
    text = (q.get("q") or [""])[0].strip()
    if text:
        where.append("(e.full_name LIKE ? OR e.employee_no LIKE ?)")
        params += ["%" + text + "%"] * 2
    where, params = _scoped(con, user, "e.id", where or ["1=1"], params)
    return rows(con, """SELECT e.*, o.name AS outlet_name, o.code AS outlet_code, o.country_code, d.code AS department_code,
                        m.full_name AS manager_name, m.employee_no AS manager_no, u.id AS user_id, u.perm_level
                        FROM employees e JOIN outlets o ON o.id = e.outlet_id JOIN departments d ON d.id = e.department_id
                        LEFT JOIN employees m ON m.id = e.manager_id LEFT JOIN users u ON u.employee_id = e.id
                        WHERE %s ORDER BY e.status, e.full_name""" % " AND ".join(where), params)


def _check_emp(con, data, eid=None):
    errs = {}
    if "full_name" in data and not (data["full_name"] or "").strip():
        errs["full_name"] = "required"
    if "outlet_id" in data and not one(con, "SELECT id FROM outlets WHERE id = ?", (data["outlet_id"],)):
        errs["outlet_id"] = "required"
    if "department_id" in data and not one(con, "SELECT id FROM departments WHERE id = ?", (data["department_id"],)):
        errs["department_id"] = "required"
    if "position_code" in data and not one(con, "SELECT code FROM positions WHERE code = ?", (data["position_code"],)):
        errs["position_code"] = "required"
    if "status" in data and data["status"] not in ("ACTIVE", "INACTIVE"):
        errs["status"] = "invalid"
    if "job_title" in data and data["job_title"] not in (None, "", "CEO", "COO", "CMO"):
        errs["job_title"] = "invalid"
    m = data.get("manager_id")
    if m not in (None, ""):
        if not one(con, "SELECT id FROM employees WHERE id = ?", (m,)):
            errs["manager_id"] = "required"
        elif eid and (int(m) == eid or int(m) in orgchart.downline(con, eid)):
            errs["manager_id"] = "cycle"     # a reporting line may not loop back
    return errs


def _sync_role(con, eid):
    """Someone who now has direct reports gets the MANAGER data scope (never downgraded automatically)."""
    if orgchart.direct_reports(con, eid):
        con.execute("UPDATE users SET role = 'MANAGER' WHERE employee_id = ? AND role = 'EMPLOYEE'", (eid,))


@route("POST", "/api/admin/employees")
def emp_create(con, user, q, body, args):
    need(con, user, "MANAGE_EMPLOYEES")
    no = (body.get("employee_no") or "").strip().upper()
    errs = _check_emp(con, {k: body.get(k) for k in EMP_FIELDS if k != "status"})
    for k in ("full_name", "outlet_id", "department_id", "position_code"):
        if not body.get(k):
            errs[k] = "required"
    if not no:
        errs["employee_no"] = "required"
    elif one(con, "SELECT id FROM employees WHERE employee_no = ?", (no,)):
        errs["employee_no"] = "duplicate"     # Employee ID is the primary identifier
    if errs:
        raise HttpError(400, "validation", {"errors": errs})
    eid = con.execute("""INSERT INTO employees(employee_no, full_name, outlet_id, department_id, position_code, job_title,
                         manager_id, hire_date) VALUES (?,?,?,?,?,?,?,?)""",
                      (no, body["full_name"].strip(), int(body["outlet_id"]), int(body["department_id"]),
                       body["position_code"], body.get("job_title") or None, body.get("manager_id") or None,
                       body.get("hire_date") or None)).lastrowid
    con.execute("INSERT INTO users(employee_id, role, perm_level) VALUES (?, 'EMPLOYEE', 'EMPLOYEE')", (eid,))  # minimum access
    if body.get("manager_id"):
        _sync_role(con, int(body["manager_id"]))
    con.execute("INSERT INTO employee_history(employee_id, at, user_id, field, new_value, reason) VALUES (?,?,?,?,?,?)",
                (eid, now(), user["id"], "CREATED", no, body.get("reason")))
    audit.log(con, user["id"], "EMPLOYEE_CREATED", "employee", eid, {"employee_no": no})
    con.commit()
    return {"id": eid}


def _update_emp(con, user, eid, data, reason):
    e = one(con, "SELECT * FROM employees WHERE id = ?", (eid,))
    if not e:
        raise HttpError(404, "not_found")
    data = {k: (data[k] if data[k] != "" else None) for k in EMP_FIELDS if k in data}
    for k in ("outlet_id", "department_id", "manager_id"):
        if data.get(k) is not None:
            data[k] = int(data[k])
    errs = _check_emp(con, data, eid)
    if errs:
        raise HttpError(400, "validation", {"errors": errs})
    changed = {k: v for k, v in data.items() if str(e[k] if e[k] is not None else "") != str(v if v is not None else "")}
    for k, v in changed.items():
        con.execute("""INSERT INTO employee_history(employee_id, at, user_id, field, old_value, new_value, reason)
                       VALUES (?,?,?,?,?,?,?)""", (eid, now(), user["id"], k, e[k], v, reason))
    if changed:
        con.execute("UPDATE employees SET %s WHERE id = ?" % ", ".join("%s = ?" % k for k in changed),
                    list(changed.values()) + [eid])
        if changed.get("manager_id"):
            _sync_role(con, changed["manager_id"])
        if changed.get("status") == "INACTIVE":
            con.execute("DELETE FROM sessions WHERE user_id IN (SELECT id FROM users WHERE employee_id = ?)", (eid,))
    return changed


@route("PUT", "/api/admin/employees/:id")
def emp_update(con, user, q, body, args):
    need(con, user, "MANAGE_EMPLOYEES")
    eid = int(args["id"])
    if not access.in_scope(_scope(con, user), eid):
        raise HttpError(403, "forbidden")
    changed = _update_emp(con, user, eid, body, (body.get("reason") or "").strip() or None)
    if changed:
        audit.log(con, user["id"], "EMPLOYEE_UPDATED", "employee", eid, {"changed": changed, "reason": body.get("reason")})
    con.commit()
    return {"changed": changed}


@route("GET", "/api/admin/employees/:id/history")
def emp_history(con, user, q, body, args):
    need(con, user, "ADMIN_PORTAL")
    eid = int(args["id"])
    if not access.in_scope(_scope(con, user), eid):
        raise HttpError(403, "forbidden")
    return rows(con, """SELECT h.*, x.full_name AS by_name FROM employee_history h LEFT JOIN users u ON u.id = h.user_id
                        LEFT JOIN employees x ON x.id = u.employee_id WHERE h.employee_id = ? ORDER BY h.id DESC""", (eid,))


IMPORT_COLUMNS = ["employee_no", "full_name", "outlet_code", "department_code", "position_code", "manager_employee_no",
                  "hire_date", "status"]


@route("POST", "/api/admin/employees/import")
def emp_import(con, user, q, body, args):
    """CSV with IMPORT_COLUMNS (header row). New Employee IDs are added, existing ones updated with history."""
    need(con, user, "MANAGE_EMPLOYEES")
    text = body.get("csv") or ""
    if len(text) > 2_000_000:
        raise HttpError(400, "too_large")
    reader = csv.DictReader(io.StringIO(text.lstrip("﻿")))
    if not reader.fieldnames or "employee_no" not in reader.fieldnames:
        raise HttpError(400, "validation", {"errors": {"csv": "header"}})
    outlets = {r["code"]: r["id"] for r in rows(con, "SELECT id, code FROM outlets")}
    depts = {r["code"]: r["id"] for r in rows(con, "SELECT id, code FROM departments")}
    data, errors = [], []
    for n, r in enumerate(reader, start=2):
        no = (r.get("employee_no") or "").strip().upper()
        if not no:
            errors.append({"line": n, "error": "employee_no"})
            continue
        d = {"no": no, "line": n, "manager_no": (r.get("manager_employee_no") or "").strip().upper() or None}
        for src, dst, table in (("outlet_code", "outlet_id", outlets), ("department_code", "department_id", depts)):
            v = (r.get(src) or "").strip()
            if v:
                if v not in table:
                    errors.append({"line": n, "error": src})
                    d = None
                    break
                d[dst] = table[v]
        if d is None:
            continue
        for k in ("full_name", "position_code", "hire_date", "status"):
            v = (r.get(k) or "").strip()
            if v:
                d[k] = v
        data.append(d)
    if errors:
        raise HttpError(400, "validation", {"errors": {"lines": errors[:50]}})
    created = updated = 0
    # pass 1: create / update without managers; pass 2: reporting lines
    for d in data:
        e = one(con, "SELECT id FROM employees WHERE employee_no = ?", (d["no"],))
        fields = {k: d[k] for k in ("full_name", "outlet_id", "department_id", "position_code", "hire_date", "status") if k in d}
        if e:
            if _update_emp(con, user, e["id"], fields, "import"):
                updated += 1
        else:
            miss = [k for k in ("full_name", "outlet_id", "department_id", "position_code") if k not in fields]
            if miss:
                con.rollback()
                raise HttpError(400, "validation", {"errors": {"lines": [{"line": d["line"], "error": miss[0]}]}})
            errs = _check_emp(con, fields)
            if errs:
                con.rollback()
                raise HttpError(400, "validation", {"errors": {"lines": [{"line": d["line"], "error": list(errs)[0]}]}})
            eid = con.execute("""INSERT INTO employees(employee_no, full_name, outlet_id, department_id, position_code,
                                 hire_date, status) VALUES (?,?,?,?,?,?,?)""",
                              (d["no"], fields["full_name"], fields["outlet_id"], fields["department_id"],
                               fields["position_code"], fields.get("hire_date"), fields.get("status") or "ACTIVE")).lastrowid
            con.execute("INSERT INTO users(employee_id, role, perm_level) VALUES (?, 'EMPLOYEE', 'EMPLOYEE')", (eid,))
            con.execute("INSERT INTO employee_history(employee_id, at, user_id, field, new_value, reason) VALUES (?,?,?,?,?,?)",
                        (eid, now(), user["id"], "CREATED", d["no"], "import"))
            created += 1
    for d in data:
        if d["manager_no"]:
            m = one(con, "SELECT id FROM employees WHERE employee_no = ?", (d["manager_no"],))
            if not m:
                con.rollback()
                raise HttpError(400, "validation", {"errors": {"lines": [{"line": d["line"], "error": "manager_employee_no"}]}})
            eid = one(con, "SELECT id FROM employees WHERE employee_no = ?", (d["no"],))["id"]
            try:
                if _update_emp(con, user, eid, {"manager_id": m["id"]}, "import"):
                    updated += 0
            except HttpError:
                con.rollback()
                raise HttpError(400, "validation", {"errors": {"lines": [{"line": d["line"], "error": "manager_employee_no"}]}})
    audit.log(con, user["id"], "EMPLOYEE_IMPORT", "employee", None, {"created": created, "updated": updated, "rows": len(data)})
    con.commit()
    return {"created": created, "updated": updated, "rows": len(data)}


# ================================================================ permissions (MANAGE_PERMISSIONS)
@route("GET", "/api/admin/users")
def users_list(con, user, q, body, args):
    need(con, user, "MANAGE_PERMISSIONS")
    out = rows(con, """SELECT u.id, u.perm_level, u.role, u.password_hash IS NOT NULL AS has_password, e.id AS employee_id,
                       e.full_name, e.employee_no, e.position_code, e.job_title, e.status, o.name AS outlet_name
                       FROM users u JOIN employees e ON e.id = u.employee_id JOIN outlets o ON o.id = e.outlet_id
                       ORDER BY CASE u.perm_level %s END, e.full_name"""
               % " ".join("WHEN '%s' THEN %d" % (lv, i) for i, lv in enumerate(perms.LEVELS)))
    for u in out:
        u["overrides"] = perms.overrides(con, u["id"])
        u["caps"] = sorted(perms.effective(con, u))
    return {"users": out, "levels": perms.LEVELS, "caps": perms.CAPS,
            "defaults": {k: sorted(v) for k, v in perms.DEFAULTS.items()}}


@route("PUT", "/api/admin/users/:id")
def users_update(con, user, q, body, args):
    need(con, user, "MANAGE_PERMISSIONS")
    uid = int(args["id"])
    target = one(con, "SELECT * FROM users WHERE id = ?", (uid,))
    if not target:
        raise HttpError(404, "not_found")
    reason = (body.get("reason") or "").strip()
    if not reason:
        raise HttpError(400, "validation", {"errors": {"reason": "required"}})
    lvl = body.get("level")
    if lvl is not None:
        if lvl not in perms.LEVELS:
            raise HttpError(400, "validation", {"errors": {"level": "invalid"}})
        if "SUPER_ADMIN" in (lvl, target["perm_level"]) and user["perm_level"] != "SUPER_ADMIN":
            raise HttpError(403, "forbidden")   # only a Super Admin grants or removes Super Admin
    caps = body.get("caps") or {}
    for c in caps:
        if c not in perms.CAPS:
            raise HttpError(400, "validation", {"errors": {"caps": c}})
    if uid == user["id"] and (caps.get("MANAGE_PERMISSIONS") is False
                              or (lvl and "MANAGE_PERMISSIONS" not in perms.DEFAULTS[lvl]
                                  and not perms.overrides(con, uid).get("MANAGE_PERMISSIONS"))):
        raise HttpError(409, "self_lockout")     # nobody removes their own permission management
    if lvl is not None and lvl != target["perm_level"]:
        perms.set_level(con, user["id"], uid, lvl, reason)
    for c, v in caps.items():
        if v not in (True, False, None):
            raise HttpError(400, "validation", {"errors": {"caps": c}})
        perms.set_cap(con, user["id"], uid, c, v, reason)
    con.commit()
    u = dict(one(con, "SELECT * FROM users WHERE id = ?", (uid,)))
    return {"id": uid, "perm_level": u["perm_level"], "caps": sorted(perms.effective(con, u))}


@route("POST", "/api/admin/users/:id/password")
def users_password(con, user, q, body, args):
    """Issue a temporary password (shown once); the person must change it after signing in."""
    import auth
    need(con, user, "MANAGE_PERMISSIONS")
    uid = int(args["id"])
    if not one(con, "SELECT id FROM users WHERE id = ?", (uid,)):
        raise HttpError(404, "not_found")
    pw = auth.temporary_password()
    con.execute("UPDATE users SET password_hash = ?, must_change_password = 1 WHERE id = ?", (auth.hash_password(pw), uid))
    con.execute("DELETE FROM sessions WHERE user_id = ?", (uid,))
    audit.log(con, user["id"], "PASSWORD_SET", "user", uid, {"temporary": True})
    con.commit()
    return {"temporary_password": pw}


# ================================================================ 3.3 cycles and assignments
@route("GET", "/api/admin/cycles")
def cycles(con, user, q, body, args):
    need(con, user, "ADMIN_PORTAL")
    return rows(con, """SELECT c.*, COUNT(r.id) AS assigned, SUM(r.status = 'COMPLETED') AS completed,
                        SUM(r.status = 'PENDING') AS pending FROM review_cycles c LEFT JOIN reviewers r ON r.cycle_id = c.id
                        GROUP BY c.id ORDER BY c.start_date DESC""")


@route("POST", "/api/admin/cycles")
def cycle_create(con, user, q, body, args):
    need(con, user, "MANAGE_ASSESSMENTS")
    errs = {}
    try:
        year = int(body.get("year"))
    except (TypeError, ValueError):
        year = None
        errs["year"] = "required"
    if body.get("period") not in qn.CYCLE_PERIODS:
        errs["period"] = "required"
    s, e = body.get("start_date") or "", body.get("end_date") or ""
    if len(s) != 10 or len(e) != 10 or s > e:
        errs["dates"] = "invalid"
    if not errs and one(con, "SELECT id FROM review_cycles WHERE year = ? AND period = ?", (year, body["period"])):
        errs["period"] = "duplicate"
    if errs:
        raise HttpError(400, "validation", {"errors": errs})
    cid = con.execute("INSERT INTO review_cycles(year, period, start_date, end_date, status) VALUES (?,?,?,?, 'OPEN')",
                      (year, body["period"], s, e)).lastrowid
    audit.log(con, user["id"], "CYCLE_CREATED", "cycle", cid, {"year": year, "period": body["period"], "start": s, "end": e})
    con.commit()
    return {"id": cid}


@route("PUT", "/api/admin/cycles/:id")
def cycle_update(con, user, q, body, args):
    need(con, user, "MANAGE_ASSESSMENTS")
    c = one(con, "SELECT * FROM review_cycles WHERE id = ?", (int(args["id"]),))
    if not c:
        raise HttpError(404, "not_found")
    ch = {}
    for k in ("start_date", "end_date"):
        if body.get(k):
            ch[k] = body[k]
    if (ch.get("start_date") or c["start_date"]) > (ch.get("end_date") or c["end_date"]):
        raise HttpError(400, "validation", {"errors": {"dates": "invalid"}})
    if body.get("status") in ("OPEN", "CLOSED") and body["status"] != c["status"]:
        ch["status"] = body["status"]
        ch["closed_at"] = now() if body["status"] == "CLOSED" else None
    if "results_released" in body:
        ch["results_released"] = 1 if body["results_released"] else 0
    if ch:
        con.execute("UPDATE review_cycles SET %s WHERE id = ?" % ", ".join("%s = ?" % k for k in ch),
                    list(ch.values()) + [c["id"]])
        audit.log(con, user["id"], "RESULTS_RELEASED" if "results_released" in ch else "CYCLE_UPDATED", "cycle", c["id"], ch)
        con.commit()
    return {"changed": ch}


@route("POST", "/api/admin/cycles/:id/generate")
def cycle_generate(con, user, q, body, args):
    need(con, user, "MANAGE_ASSESSMENTS")
    c = one(con, "SELECT * FROM review_cycles WHERE id = ?", (int(args["id"]),))
    if not c:
        raise HttpError(404, "not_found")
    if c["status"] != "OPEN":
        raise HttpError(409, "cycle_closed")
    n = workflow.generate_assignments(con, c["id"], user["id"], peers=bool(body.get("peers", True)))
    audit.log(con, user["id"], "REVIEWERS_ASSIGNED", "cycle", c["id"], {"generated": n})
    con.commit()
    return {"created": n}


@route("GET", "/api/admin/cycles/:id/assignments")
def cycle_assignments(con, user, q, body, args):
    need(con, user, "ADMIN_PORTAL")
    where, params = _filters(q, EMP_COLS)
    for k, col in (("status", "r.status"), ("reviewer_type", "r.reviewer_type")):
        v = (q.get(k) or [""])[0]
        if v:
            where.append(col + " = ?")
            params.append(v)
    text = (q.get("q") or [""])[0].strip()
    if text:
        where.append("(e.full_name LIKE ? OR x.full_name LIKE ?)")
        params += ["%" + text + "%"] * 2
    where, params = _scoped(con, user, "r.employee_id", where + ["r.cycle_id = ?"], params + [int(args["id"])])
    return rows(con, """SELECT r.id, r.employee_id, e.full_name AS employee_name, e.employee_no, r.reviewer_employee_id,
                        x.full_name AS reviewer_name, r.reviewer_type, r.status, r.assessment_id, r.reminded_at,
                        r.reopen_reason, r.reopened_at, o.name AS outlet_name,
                        (SELECT 1 FROM assessment_drafts d WHERE d.reviewer_id = r.id) AS has_draft
                        FROM reviewers r JOIN employees e ON e.id = r.employee_id JOIN employees x ON x.id = r.reviewer_employee_id
                        JOIN outlets o ON o.id = e.outlet_id WHERE %s
                        ORDER BY r.status DESC, e.full_name, r.reviewer_type LIMIT 2000""" % " AND ".join(where), params)


@route("POST", "/api/admin/cycles/:id/assignments")
def assignment_add(con, user, q, body, args):
    need(con, user, "MANAGE_ASSESSMENTS")
    c = one(con, "SELECT * FROM review_cycles WHERE id = ?", (int(args["id"]),))
    if not c or c["status"] != "OPEN":
        raise HttpError(409, "cycle_closed")
    emp = one(con, "SELECT * FROM employees WHERE id = ? AND status = 'ACTIVE'", (body.get("employee_id"),))
    rev = one(con, "SELECT u.id FROM users u JOIN employees e ON e.id = u.employee_id WHERE e.id = ? AND e.status = 'ACTIVE'",
              (body.get("reviewer_employee_id"),))
    kind = body.get("reviewer_type")
    if not emp or not rev or kind not in qn.REVIEWER_TYPES:
        raise HttpError(400, "validation", {"errors": {"form": "required"}})
    if kind == "SELF" and emp["id"] != body.get("reviewer_employee_id"):
        raise HttpError(400, "validation", {"errors": {"reviewer_type": "invalid"}})
    if kind in ("MANAGER", "DIRECT_REPORT"):
        allowed = access.allowed_reviewer_types(con, access.load_user(con, rev["id"]), emp)
        if kind not in allowed:
            raise HttpError(400, "validation", {"errors": {"reviewer_type": "not_allowed"}})
    try:
        rid = con.execute("""INSERT INTO reviewers(cycle_id, employee_id, reviewer_employee_id, reviewer_type, status,
                             assigned_by, assigned_at) VALUES (?,?,?,?, 'PENDING', ?, ?)""",
                          (c["id"], emp["id"], body["reviewer_employee_id"], kind, user["id"], now())).lastrowid
    except Exception:
        raise HttpError(409, "duplicate")
    audit.log(con, user["id"], "REVIEWERS_ASSIGNED", "assignment", rid,
              {"employee_id": emp["id"], "reviewer_employee_id": body["reviewer_employee_id"], "type": kind})
    con.commit()
    return {"id": rid}


@route("DELETE", "/api/admin/assignments/:id")
def assignment_del(con, user, q, body, args):
    need(con, user, "MANAGE_ASSESSMENTS")
    r = one(con, "SELECT * FROM reviewers WHERE id = ?", (int(args["id"]),))
    if not r:
        raise HttpError(404, "not_found")
    if r["status"] != "PENDING" or r["assessment_id"]:
        raise HttpError(409, "has_submission")     # submitted work is never deleted
    con.execute("DELETE FROM assessment_drafts WHERE reviewer_id = ?", (r["id"],))
    con.execute("DELETE FROM reviewers WHERE id = ?", (r["id"],))
    audit.log(con, user["id"], "REVIEWERS_ASSIGNED", "assignment", r["id"], {"removed": True})
    con.commit()
    return {"ok": True}


@route("POST", "/api/admin/assignments/:id/remind")
def assignment_remind(con, user, q, body, args):
    """In-app reminder: shown on the reviewer's My Dashboard (no e-mail is sent)."""
    need(con, user, "MANAGE_ASSESSMENTS")
    r = one(con, "SELECT * FROM reviewers WHERE id = ? AND status = 'PENDING'", (int(args["id"]),))
    if not r:
        raise HttpError(404, "not_found")
    con.execute("UPDATE reviewers SET reminded_at = ? WHERE id = ?", (now(), r["id"]))
    audit.log(con, user["id"], "REMINDER_SENT", "assignment", r["id"], None)
    con.commit()
    return {"ok": True}


@route("POST", "/api/admin/cycles/:id/remind")
def cycle_remind(con, user, q, body, args):
    need(con, user, "MANAGE_ASSESSMENTS")
    n = con.execute("UPDATE reviewers SET reminded_at = ? WHERE cycle_id = ? AND status = 'PENDING'",
                    (now(), int(args["id"]))).rowcount
    audit.log(con, user["id"], "REMINDER_SENT", "cycle", int(args["id"]), {"count": n})
    con.commit()
    return {"count": n}


@route("POST", "/api/admin/assignments/:id/reopen")
def assignment_reopen(con, user, q, body, args):
    need(con, user, "MANAGE_ASSESSMENTS")
    workflow.reopen(con, user["id"], int(args["id"]), body.get("reason"))
    con.commit()
    return {"ok": True}


# ================================================================ 3.4 questions / 3.5 scoring (read only)
@route("GET", "/api/admin/questions")
def questions(con, user, q, body, args):
    need(con, user, "VIEW_CONFIG")
    from db import current_version
    tr = {}
    for r in rows(con, "SELECT lang, key, value FROM translations WHERE key LIKE 'q.%'"):
        tr.setdefault(r["key"][2:], {})[r["lang"]] = r["value"]
    return {
        "version": current_version(con),
        "versions": rows(con, "SELECT * FROM questionnaire_versions ORDER BY version DESC"),
        "sections": [{"code": c, "rule": rule, "questions": [{"code": x, "text": tr.get(x, {})} for x in qn.QUESTIONS[c]]}
                     for c, _s, rule in qn.SECTIONS],
        "changes": rows(con, """SELECT k.*, p.full_name AS proposed_by_name, d.full_name AS decided_by_name
                               FROM question_changes k LEFT JOIN users pu ON pu.id = k.proposed_by
                               LEFT JOIN employees p ON p.id = pu.employee_id LEFT JOIN users du ON du.id = k.decided_by
                               LEFT JOIN employees d ON d.id = du.employee_id ORDER BY k.id DESC"""),
        "can_propose": perms.has(con, user, "MANAGE_SETTINGS"),
        "can_approve": perms.has(con, user, "MANAGE_PERMISSIONS"),
        "note": "No question is added or removed here; wording changes need a second person's approval.",
    }


@route("POST", "/api/admin/questions/changes")
def question_propose(con, user, q, body, args):
    need(con, user, "MANAGE_SETTINGS")
    code, lang, text = body.get("question_code"), body.get("lang"), (body.get("new_text") or "").strip()
    if code not in qn.ALL_QUESTIONS or lang not in ("en", "zh-Hans") or not text or len(text) > 300:
        raise HttpError(400, "validation", {"errors": {"form": "required"}})
    old = one(con, "SELECT value FROM translations WHERE lang = ? AND key = ?", (lang, "q." + code))
    cid = con.execute("""INSERT INTO question_changes(question_code, lang, old_text, new_text, reason, proposed_by, proposed_at)
                         VALUES (?,?,?,?,?,?,?)""",
                      (code, lang, old and old["value"], text, (body.get("reason") or "").strip() or None,
                       user["id"], now())).lastrowid
    audit.log(con, user["id"], "SETTINGS_CHANGED", "question_change", cid, {"question": code, "lang": lang, "proposed": True})
    con.commit()
    return {"id": cid}


@route("PUT", "/api/admin/questions/changes/:id")
def question_decide(con, user, q, body, args):
    """Approve (new questionnaire version, old wording kept in history) or reject. Never by the proposer."""
    need(con, user, "MANAGE_PERMISSIONS")
    k = one(con, "SELECT * FROM question_changes WHERE id = ? AND status = 'PROPOSED'", (int(args["id"]),))
    if not k:
        raise HttpError(404, "not_found")
    if k["proposed_by"] == user["id"]:
        raise HttpError(409, "same_person")
    decision = body.get("decision")
    if decision not in ("APPROVED", "REJECTED"):
        raise HttpError(400, "validation", {"errors": {"decision": "required"}})
    ver = None
    if decision == "APPROVED":
        from db import current_version
        cur = current_version(con)
        major, _, minor = cur.partition(".")
        ver = "%s.%d" % (major, int(minor or 0) + 1)
        while one(con, "SELECT 1 FROM questionnaire_versions WHERE version = ?", (ver,)):
            ver = "%s.%d" % (major, int(ver.split(".")[1]) + 1)
        con.execute("UPDATE questionnaire_versions SET status = 'RETIRED' WHERE status = 'ACTIVE'")
        con.execute("INSERT INTO questionnaire_versions(version, status, approved_by, approved_at, note) VALUES (?,?,?,?,?)",
                    (ver, "ACTIVE", user["id"], now(), "Wording change %s (%s)" % (k["question_code"], k["lang"])))
        con.execute("INSERT OR REPLACE INTO translations(lang, key, value) VALUES (?,?,?)",
                    (k["lang"], "q." + k["question_code"], k["new_text"]))
    con.execute("UPDATE question_changes SET status = ?, decided_by = ?, decided_at = ?, version = ? WHERE id = ?",
                (decision, user["id"], now(), ver, k["id"]))
    audit.log(con, user["id"], "SETTINGS_CHANGED", "question_change", k["id"], {"decision": decision, "version": ver})
    con.commit()
    return {"status": decision, "version": ver}


@route("GET", "/api/admin/scoring")
def scoring_config(con, user, q, body, args):
    need(con, user, "VIEW_CONFIG")
    return {
        "read_only": True,
        "thresholds": {"high_min": scoring.HIGH_MIN, "medium_min": scoring.MEDIUM_MIN},
        "talent": scoring.TALENT_DIMENSIONS,
        "culture": [{"code": c, "items": i} for c, i in scoring.CULTURE_DIMENSIONS],
        "core_rule": {"mindset": scoring.CORE_MIN_MINDSET, "passion": scoring.CORE_MIN_PASSION,
                      "ability": scoring.CORE_MIN_ABILITY, "dev_item": scoring.CORE_DEV_ITEM, "dev_min": scoring.CORE_MIN_DEV_ITEM, "fallback": scoring.CORE_FALLBACK_BOX},
        "nine_box": [{"mindset": m, "ability": a, "box": b} for (m, a), b in scoring.NINE_BOX.items()],
        "culture_risk": {"severe_item_max": scoring.SEVERE_RISK_MAX_ITEM_RATING,
                         "dimension_below": scoring.CULTURE_RISK_DIMENSION_BELOW,
                         "item_max": scoring.CULTURE_RISK_MAX_ITEM_RATING},
        "role_standard": {"min": qn.ROLE_STANDARD_MIN, "group": qn.ROLE_STANDARD_GROUP},
        "rating_scale": [c for c, _ in qn.RATING_SCALE],
        "evidence": {"required_for": list(qn.EVIDENCE_REQUIRED), "types": qn.EVIDENCE_TYPES},
        "confidence": {"high": workflow.CONF_HIGH, "medium": workflow.CONF_MED, "provisional": True,
                       "factors": ["completeness", "observability", "evidence", "agreement", "calibration"]},
    }


# ================================================================ 3.6 Nine-Box + calibration
def _prev_cycle(con, cycle_id):
    c = one(con, "SELECT start_date FROM review_cycles WHERE id = ?", (cycle_id,))
    r = one(con, "SELECT id FROM review_cycles WHERE start_date < ? ORDER BY start_date DESC LIMIT 1", (c["start_date"],))
    return r["id"] if r else None


@route("GET", "/api/admin/ninebox")
def ninebox(con, user, q, body, args):
    need(con, user, "ADMIN_PORTAL")
    cycle = _cycle(con, q)
    prev = _prev_cycle(con, cycle)
    res = _official(con, user, q, cycle)
    prev_box = {r["employee_id"]: r["box_code"] for r in
                rows(con, "SELECT employee_id, box_code FROM v_official_results WHERE cycle_id = ?", (prev,))} if prev else {}
    people, sys_counts, fin_counts = [], {}, {}
    for r in res:
        fb = workflow.final_box(con, cycle, r["employee_id"])
        pb = prev and (workflow.final_box(con, prev, r["employee_id"]) or prev_box.get(r["employee_id"]))
        people.append({"employee_id": r["employee_id"], "full_name": r["full_name"], "employee_no": r["employee_no"],
                       "position_code": r["position_code"], "outlet_code": r["outlet_code"],
                       "mindset": r["mindset"], "passion": r["passion"], "ability": r["ability"],
                       "system_box": r["box_code"], "proposed_box": workflow.proposed_box(con, cycle, r["employee_id"]),
                       "final_box": fb, "previous_box": pb})
        if r["box_code"]:
            sys_counts[r["box_code"]] = sys_counts.get(r["box_code"], 0) + 1
        if fb:
            fin_counts[fb] = fin_counts.get(fb, 0) + 1
    n = len(people)
    return {"cycle_id": cycle, "previous_cycle_id": prev, "n": n, "people": people,
            "system": {b: {"n": c, "pct": round(100 * c / n)} for b, c in sys_counts.items()},
            "final": {b: {"n": c, "pct": round(100 * c / n)} for b, c in fin_counts.items()},
            "calibrated": sum(1 for p in people if p["final_box"])}


@route("GET", "/api/admin/calibration/:id")
def calibration_get(con, user, q, body, args):
    need(con, user, "CALIBRATE")
    eid = int(args["id"])
    if not access.in_scope(_scope(con, user), eid):
        raise HttpError(403, "forbidden")
    cycle = _cycle(con, q)
    case = workflow.calibration_case(con, cycle, eid, user["employee_id"])
    case["employee"] = one(con, """SELECT e.id, e.full_name, e.employee_no, e.position_code, e.job_title, o.name AS outlet_name
                                   FROM employees e JOIN outlets o ON o.id = e.outlet_id WHERE e.id = ?""", (eid,))
    case["movement"] = movement(con, eid)
    case["cycle_id"] = cycle
    return case


def movement(con, eid):
    out = []
    for c in rows(con, """SELECT f.cycle_id, c.year, c.period, f.box_code FROM v_official_results f
                          JOIN review_cycles c ON c.id = f.cycle_id WHERE f.employee_id = ? ORDER BY c.start_date""", (eid,)):
        c["final_box"] = workflow.final_box(con, c["cycle_id"], eid)
        c["proposed_box"] = workflow.proposed_box(con, c["cycle_id"], eid)
        out.append(c)
    return out


@route("POST", "/api/admin/calibration")
def calibration_post(con, user, q, body, args):
    need(con, user, "CALIBRATE")
    eid = int(body.get("employee_id") or 0)
    if not access.in_scope(_scope(con, user), eid):
        raise HttpError(403, "forbidden")
    cycle = int(body.get("cycle_id") or 0)
    if not one(con, "SELECT id FROM review_cycles WHERE id = ?", (cycle,)):
        raise HttpError(400, "validation", {"errors": {"cycle_id": "required"}})
    cid = workflow.record_calibration(con, user, cycle, eid, "FINAL", body.get("box_code"), body.get("justification"))
    con.commit()
    return {"id": cid}


# ================================================================ 3.7 360 dashboard
@route("GET", "/api/admin/360")
def dash_360(con, user, q, body, args):
    """Per employee: each rater group separately with its number of respondents. No single combined score."""
    import three_sixty
    need(con, user, "ADMIN_PORTAL")
    cycle = _cycle(con, q)
    where, params = _filters(q, {k: v.replace("f.", "a.") for k, v in RESULT_COLS.items() if k != "country_code"})
    where, params = _scoped(con, user, "a.employee_id", where + ["a.cycle_id = ?", "a.status = 'SUBMITTED'",
                                                                 "a.superseded_by IS NULL"], params + [cycle])
    data = rows(con, """SELECT a.employee_id, e.full_name, a.reviewer_type, COUNT(*) AS n,
                        AVG(t.mindset) AS mindset, AVG(t.passion) AS passion, AVG(t.ability) AS ability
                        FROM assessments a JOIN employees e ON e.id = a.employee_id
                        LEFT JOIN talent_scores t ON t.assessment_id = a.id
                        WHERE %s GROUP BY a.employee_id, a.reviewer_type ORDER BY e.full_name""" % " AND ".join(where), params)
    people = {}
    for r in data:
        p = people.setdefault(r["employee_id"], {"employee_id": r["employee_id"], "full_name": r["full_name"], "groups": {}})
        p["groups"][r["reviewer_type"]] = {"n": r["n"], **{k: round(r[k], 2) if r[k] is not None else None
                                                         for k in ("mindset", "passion", "ability")}}
    for p in people.values():
        flags = []
        for k in ("mindset", "passion", "ability"):
            vals = [(g, v[k]) for g, v in p["groups"].items() if v[k] is not None]
            if len(vals) >= 2:
                hi, lo = max(vals, key=lambda x: x[1]), min(vals, key=lambda x: x[1])
                if hi[1] - lo[1] >= three_sixty.GAP_THRESHOLD:
                    flags.append({"dimension": k, "high": hi[0], "low": lo[0], "gap": round(hi[1] - lo[1], 2)})
        p["material"] = flags
        p["sources"] = len(p["groups"])
    return {"cycle_id": cycle, "gap_threshold": three_sixty.GAP_THRESHOLD, "people": list(people.values())}


# ================================================================ 3.8 culture analytics
@route("GET", "/api/admin/culture")
def culture(con, user, q, body, args):
    need(con, user, "ADMIN_PORTAL")
    by = (q.get("by") or ["outlet"])[0]
    if by not in ("employee", "outlet", "department", "org", "trend"):
        raise HttpError(400, "bad_parameter", {"param": "by"})
    dims = [c for c, _ in scoring.CULTURE_DIMENSIONS]
    if by == "trend":
        where, params = _filters(q, RESULT_COLS)
        where, params = _scoped(con, user, "f.employee_id", where or ["1=1"], params)
        data = rows(con, """SELECT f.cycle_id, c.year, c.period, cs.dimension, AVG(cs.score) AS s, COUNT(cs.score) AS n
                            FROM v_official_results f JOIN review_cycles c ON c.id = f.cycle_id
                            JOIN culture_scores cs ON cs.assessment_id = f.assessment_id WHERE %s
                            GROUP BY f.cycle_id, cs.dimension ORDER BY c.start_date""" % " AND ".join(where), params)
        series = {}
        for r in data:
            pt = series.setdefault(r["cycle_id"], {"cycle_id": r["cycle_id"], "label": "%d %s" % (r["year"], r["period"]),
                                                   "values": {}, "n": 0})
            pt["n"] = max(pt["n"], r["n"])
            pt["values"][r["dimension"]] = round(r["s"], 2) if r["s"] is not None and r["n"] >= MIN_GROUP else None
        return {"by": by, "dimensions": dims, "min_group": MIN_GROUP, "series": list(series.values())}
    cycle = _cycle(con, q)
    res = _official(con, user, q, cycle)
    ids = [r["assessment_id"] for r in res]
    marks = ",".join("?" * len(ids)) or "NULL"
    sc = {}
    for r in rows(con, "SELECT assessment_id, dimension, score, items_rated FROM culture_scores WHERE assessment_id IN (%s)"
                  % marks, ids):
        sc.setdefault(r["assessment_id"], {})[r["dimension"]] = r
    keyf = {"employee": lambda r: (r["employee_id"], r["full_name"]),
            "outlet": lambda r: (r["outlet_id"], r["outlet_code"]),
            "department": lambda r: (r["department_id"], r["department_code"]),
            "org": lambda r: ("ALL", "")}[by]
    groups = {}
    for r in res:
        k, label = keyf(r)
        groups.setdefault(k, {"key": k, "label": label, "members": []})["members"].append(r["assessment_id"])
    out = []
    for g in groups.values():
        row = {"key": g["key"], "label": g["label"], "n": len(g["members"]), "values": {}}
        for d in dims:
            vals = [sc.get(a, {}).get(d) for a in g["members"]]
            vals = [v["score"] for v in vals if v and v["score"] is not None]
            enough = len(vals) >= (1 if by == "employee" else MIN_GROUP)
            row["values"][d] = round(sum(vals) / len(vals), 2) if vals and enough else None
        row["insufficient"] = all(v is None for v in row["values"].values())
        out.append(row)
    out.sort(key=lambda r: str(r["label"]))
    return {"by": by, "cycle_id": cycle, "dimensions": dims, "min_group": MIN_GROUP, "groups": out}


# ================================================================ 3.9 development tracking
@route("GET", "/api/admin/development")
def development(con, user, q, body, args):
    need(con, user, "ADMIN_PORTAL")
    where, params = [], []
    for k in ("approval", "progress"):
        v = (q.get(k) or [""])[0]
        if v:
            where.append("p.%s = ?" % k)
            params.append(v)
    c = int_arg(q, "cycle_id")
    if c:
        where.append("p.cycle_id = ?")
        params.append(c)
    where, params = _scoped(con, user, "p.employee_id", where or ["1=1"], params)
    return rows(con, """SELECT p.*, e.full_name AS employee_name, e.employee_no, r.full_name AS responsible_name,
                        c.year, c.period, (SELECT COUNT(*) FROM development_history h WHERE h.plan_id = p.id) AS changes
                        FROM development_plans p JOIN employees e ON e.id = p.employee_id
                        JOIN review_cycles c ON c.id = p.cycle_id LEFT JOIN employees r ON r.id = p.responsible_employee_id
                        WHERE %s ORDER BY c.start_date DESC, e.full_name""" % " AND ".join(where), params)


# ================================================================ 3.10 HQ reporting / exports
def _report(con, user, q, kind):
    cycle = _cycle(con, q)
    if kind == "completion":
        data = cycle_assignments(con, user, q, {}, {"id": cycle})
        head = ["employee_no", "employee", "outlet", "reviewer_type", "reviewer", "status", "reminded_at", "reopen_reason"]
        return head, [[r["employee_no"], r["employee_name"], r["outlet_name"], r["reviewer_type"], r["reviewer_name"],
                       r["status"], r["reminded_at"], r["reopen_reason"]] for r in data]
    if kind in ("dimensions", "ninebox"):
        res = _official(con, user, q, cycle)
        if kind == "dimensions":
            head = ["employee_no", "employee", "outlet", "department", "position", "mindset", "passion", "ability",
                    "mindset_level", "passion_level", "ability_level", "questionnaire_version"]
            return head, [[r["employee_no"], r["full_name"], r["outlet_code"], r["department_code"], r["position_code"],
                           r["mindset"], r["passion"], r["ability"], r["mindset_level"], r["passion_level"],
                           r["ability_level"], r["questionnaire_version"]] for r in res]
        nb = ninebox(con, user, q, {}, {})
        head = ["employee_no", "employee", "system_box", "manager_proposed", "final_calibrated", "previous_box"]
        return head, [[p["employee_no"], p["full_name"], p["system_box"], p["proposed_box"], p["final_box"],
                       p["previous_box"]] for p in nb["people"]]
    if kind == "culture":
        cu = culture(con, user, dict(q, by=[(q.get("by") or ["outlet"])[0]]), {}, {})
        head = ["group", "n"] + cu["dimensions"]
        return head, [[g["label"], g["n"]] + [g["values"][d] if g["values"][d] is not None else "Insufficient Data"
                                              for d in cu["dimensions"]] for g in cu["groups"]]
    if kind == "reviewers":
        d = dash_360(con, user, q, {}, {})
        head = ["employee", "reviewer_group", "respondents", "mindset", "passion", "ability", "material_difference"]
        out = []
        for p in d["people"]:
            flag = "; ".join("%s %s>%s %.2f" % (f["dimension"], f["high"], f["low"], f["gap"]) for f in p["material"])
            for g, v in p["groups"].items():
                out.append([p["full_name"], g, v["n"], v["mindset"], v["passion"], v["ability"], flag])
        return head, out
    if kind == "development":
        data = development(con, user, dict(q, cycle_id=[]), {}, {})
        head = ["employee_no", "employee", "cycle", "strength", "development_area", "action", "responsible", "target_date",
                "progress", "approval", "follow_up", "changes"]
        return head, [[r["employee_no"], r["employee_name"], "%s %s" % (r["year"], r["period"]), r["strength"],
                       r["development_area"], r["action"], r["responsible_name"], r["target_date"], r["progress"],
                       r["approval"], r["follow_up"], r["changes"]] for r in data]
    if kind == "role":
        where, params = _scoped(con, user, "a.employee_id", ["a.cycle_id = ?", "a.reviewer_type = 'MANAGER'",
                                                             "a.status = 'SUBMITTED'", "a.superseded_by IS NULL"], [cycle])
        data = rows(con, """SELECT e.employee_no, e.full_name, a.position_code, rs.role_set, rs.score, rs.level, rs.items_rated
                            FROM role_scores rs JOIN assessments a ON a.id = rs.assessment_id JOIN employees e ON e.id = a.employee_id
                            WHERE %s ORDER BY e.full_name""" % " AND ".join(where), params)
        head = ["employee_no", "employee", "position", "role_set", "role_score", "level", "items_rated"]
        return head, [[r["employee_no"], r["full_name"], r["position_code"], r["role_set"], r["score"], r["level"],
                       r["items_rated"]] for r in data]
    raise HttpError(404, "not_found")


REPORTS = ["completion", "dimensions", "culture", "ninebox", "reviewers", "development", "role"]


@route("GET", "/api/admin/export/:kind")
def export(con, user, q, body, args):
    need(con, user, "EXPORT")
    kind = args["kind"]
    if kind not in REPORTS:
        raise HttpError(404, "not_found")
    fmt = (q.get("format") or ["csv"])[0]
    if fmt not in ("csv", "xlsx"):
        raise HttpError(400, "bad_parameter", {"param": "format"})
    head, data = _report(con, user, q, kind)
    cycle = _cycle(con, q)
    c = one(con, "SELECT year, period FROM review_cycles WHERE id = ?", (cycle,))
    name = "omi-%s-%d-%s.%s" % (kind, c["year"], c["period"], fmt)
    if fmt == "csv":
        buf = io.StringIO()
        w = csv.writer(buf)
        w.writerow(head)
        w.writerows(data)
        blob, mime = ("﻿" + buf.getvalue()).encode("utf-8"), "text/csv"
    else:
        blob, mime = xlsx.build(head, data, kind), "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"
    audit.log(con, user["id"], "EXPORT", "report", kind, {"format": fmt, "cycle_id": cycle, "rows": len(data)})
    con.commit()
    return {"filename": name, "mime": mime, "rows": len(data), "data_b64": base64.b64encode(blob).decode("ascii")}


# ================================================================ audit log
@route("GET", "/api/admin/audit")
def audit_list(con, user, q, body, args):
    need(con, user, "VIEW_AUDIT")
    act = (q.get("action") or [""])[0] or None
    return {"actions": audit.ACTIONS, "entries": audit.recent(con, min(int_arg(q, "limit", 300), 2000), act)}
