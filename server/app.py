"""OMI Talent Rating System — HTTP API + static web server (Python standard library only).

    python3 server/app.py --port 8860 --db data/omi.db [--seed]

JSON API under /api, the web app from /web. Stateless token auth (Bearer), so the same API
serves the web app today and a mobile app later.
"""
import argparse
import json
import mimetypes
import os
import secrets
import sys
import threading
from urllib.parse import parse_qs, urlparse

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

import access  # noqa: E402
import analytics  # noqa: E402
import audit  # noqa: E402
import auth as authn  # noqa: E402
import perms  # noqa: E402
import assessments  # noqa: E402
import growth  # noqa: E402
import orgchart  # noqa: E402
import scoring  # noqa: E402
import settings  # noqa: E402
import questionnaire as qn  # noqa: E402
from db import LANGS, ROOT, connect, current_version, init_schema, now, one, rows  # noqa: E402

WEB_DIR = os.path.join(ROOT, "web")
LOCK = threading.Lock()   # SQLite: serialise access; swap for a pool on PostgreSQL
CON = None
DEMO = False              # demo mode: password-free account picker (public demo / local testing only)


from router import ROUTES, HttpError, route, match, int_arg, need  # noqa: E402,F401
import workflow  # noqa: E402,F401  (registers /api/my/*, /api/development, /api/calibration)
import admin_api  # noqa: E402,F401  (registers /api/admin/*)


def latest_cycle_id(con):
    r = one(con, """SELECT c.id FROM review_cycles c WHERE EXISTS
                    (SELECT 1 FROM assessments a WHERE a.cycle_id = c.id) ORDER BY c.start_date DESC, c.id DESC LIMIT 1""")
    if not r:   # no ratings yet: the current (latest) cycle, so dashboards show empty instead of failing
        r = one(con, "SELECT id FROM review_cycles ORDER BY start_date DESC, id DESC LIMIT 1")
    return r["id"] if r else None


def need_dash(con, user):
    if not access.can_view_dashboards(con, user):
        raise HttpError(403, "forbidden")


# ---------------------------------------------------------------- auth
@route("GET", "/api/auth-mode", auth=False)
def auth_mode(con, user, q, body, args):
    return {"demo": DEMO}


@route("GET", "/api/demo-users", auth=False)
def demo_users(con, user, q, body, args):
    """DEMO ONLY: list of accounts for the password-free picker. Not available outside demo mode."""
    if not DEMO:
        raise HttpError(404, "not_found")
    return rows(con, """SELECT u.id, u.role, u.perm_level, e.full_name, e.position_code, e.job_title, o.name AS outlet_name
                        FROM users u JOIN employees e ON e.id = u.employee_id JOIN outlets o ON o.id = e.outlet_id
                        WHERE e.status = 'ACTIVE'
                        ORDER BY CASE u.perm_level %s END, e.full_name""" % " ".join(
        "WHEN '%s' THEN %d" % (lv, i) for i, lv in enumerate(perms.LEVELS)))


@route("POST", "/api/login", auth=False)
def login(con, user, q, body, args):
    if DEMO and body.get("user_id"):
        u = one(con, """SELECT u.id FROM users u JOIN employees e ON e.id = u.employee_id
                        WHERE u.id = ? AND e.status = 'ACTIVE'""", (body.get("user_id"),))
        if not u:
            raise HttpError(401, "unknown_user")
    else:
        key = str(body.get("employee_no") or "").strip().upper()
        if not key or authn.throttled(key):
            raise HttpError(429 if key else 401, "too_many_attempts" if key else "bad_credentials")
        u = one(con, """SELECT u.id, u.password_hash FROM users u JOIN employees e ON e.id = u.employee_id
                        WHERE UPPER(e.employee_no) = ? AND e.status = 'ACTIVE'""", (key,))
        if not u or not authn.verify_password(str(body.get("password") or ""), u["password_hash"]):
            authn.failed(key)
            raise HttpError(401, "bad_credentials")
    token = authn.new_session(con, u["id"])
    con.commit()
    return {"token": token}


@route("PUT", "/api/me/password")
def change_password(con, user, q, body, args):
    cur = one(con, "SELECT password_hash FROM users WHERE id = ?", (user["id"],))
    if cur["password_hash"] and not authn.verify_password(str(body.get("current") or ""), cur["password_hash"]):
        raise HttpError(400, "bad_credentials")
    if not authn.password_ok(body.get("new")):
        raise HttpError(400, "weak_password")
    con.execute("UPDATE users SET password_hash = ?, must_change_password = 0 WHERE id = ?",
                (authn.hash_password(body["new"]), user["id"]))
    con.execute("DELETE FROM sessions WHERE user_id = ? AND token != ?", (user["id"], user["_token"]))
    audit.log(con, user["id"], "PASSWORD_SET", "user", user["id"], {"self": True})
    con.commit()
    return {"ok": True}


@route("POST", "/api/logout")
def logout(con, user, q, body, args):
    con.execute("DELETE FROM sessions WHERE token = ?", (user["_token"],))
    con.commit()
    return {"ok": True}


@route("GET", "/api/me")
def me(con, user, q, body, args):
    u = {k: v for k, v in user.items() if not k.startswith("_")}
    u["caps"] = sorted(perms.caps_of(con, user))
    u["is_admin"] = "ADMIN_PORTAL" in u["caps"]
    u["can_view_dashboards"] = access.can_view_dashboards(con, user)
    u["can_manage_pipeline"] = access.can_manage_pipeline(con, user)
    u["has_team"] = bool(orgchart.direct_reports(con, user["employee_id"]))
    u["demo"] = DEMO
    return u


@route("PUT", "/api/me/lang")
def set_lang(con, user, q, body, args):
    lang = body.get("lang")
    if lang not in LANGS:
        raise HttpError(400, "bad_lang")
    con.execute("UPDATE users SET preferred_lang = ? WHERE id = ?", (lang, user["id"]))
    con.commit()
    return {"ok": True}


# ---------------------------------------------------------------- reference data / i18n
@route("GET", "/api/i18n/:lang", auth=False)
def i18n(con, user, q, body, args):
    data = {r["key"]: r["value"] for r in rows(con, "SELECT key, value FROM translations WHERE lang = ?", (args["lang"],))}
    if not data:
        raise HttpError(404, "unknown_lang")
    return data


@route("GET", "/api/meta")
def meta(con, user, q, body, args):
    return {
        "outlets": rows(con, "SELECT id, code, name, country_code, is_hq FROM outlets WHERE active = 1 ORDER BY is_hq DESC, name"),
        "anonymous_groups": sorted(settings.anonymous_groups(con)),
        "role_standard": {"min": qn.ROLE_STANDARD_MIN, "group": qn.ROLE_STANDARD_GROUP},
        "departments": rows(con, """SELECT id, code, kind, parent_id FROM departments
                                    WHERE active = 1 AND kind != 'COMPANY' ORDER BY seq, code"""),
        "positions": rows(con, "SELECT * FROM positions ORDER BY rank, code"),
        "countries": [r["code"] for r in rows(con, "SELECT code FROM countries ORDER BY code")],
        "reviewer_types": qn.REVIEWER_TYPES,
        "periods": qn.CYCLE_PERIODS,
        "years": list(range(2024, 2031)),
        "latest_released_cycle_id": latest_released_cycle_id(con),
        "evidence_types": qn.EVIDENCE_TYPES, "evidence_required": list(qn.EVIDENCE_REQUIRED),
        "evidence_fields": qn.EVIDENCE_FIELDS, "evidence_prompt": qn.EVIDENCE_PROMPT_RATINGS,
        "key_competencies": qn.KEY_COMPETENCIES, "value_outcomes": qn.VALUE_OUTCOMES,
        "dev_verification": workflow.VERIFICATION, "dev_progress": workflow.PROGRESS,
        "evidence_max": qn.EVIDENCE_NOTE_MAX,
        "cycles": rows(con, """SELECT c.id, c.year, c.period, c.status, c.results_released, c.start_date, c.end_date,
                               (SELECT COUNT(*) FROM assessments a WHERE a.cycle_id = c.id) AS n
                               FROM review_cycles c ORDER BY c.start_date DESC, c.period DESC"""),
        "latest_cycle_id": latest_cycle_id(con),
        "rating_scale": [c for c, _ in qn.RATING_SCALE],
        "strength_options": qn.STRENGTH_OPTIONS,
        "competency_groups": [{"code": g, "items": cs} for g, cs in qn.COMPETENCY_GROUPS],
        "sections": [{"code": c, "rule": r, "questions": qn.QUESTIONS[c]} for c, _s, r in qn.SECTIONS],
        "culture_items": [{"code": c, "items": i} for c, i in scoring.CULTURE_DIMENSIONS],
        "archive": qn.ARCHIVE,
        "questionnaire_version": current_version(con),
        "role_sets": {"by_title": qn.ROLE_SET_BY_TITLE, "by_position": qn.ROLE_SET_BY_POSITION, "all": qn.ROLE_SETS},
        "pipeline_roles": qn.PIPELINE_ROLES,
        "readiness": qn.READINESS,
        "turnover_levels": qn.TURNOVER_RISK,
        "text_max": qn.TEXT_FIELD_MAX,
        "growth": growth.meta(),
        "growth_cycles": rows(con, """SELECT c.id, c.year, c.period, COUNT(*) AS n FROM review_cycles c
                                     JOIN assessments a ON a.cycle_id = c.id JOIN growth_profiles g ON g.assessment_id = a.id
                                     GROUP BY c.id ORDER BY c.start_date DESC"""),
    }


# ---------------------------------------------------------------- employees
@route("GET", "/api/employees")
def employees(con, user, q, body, args):
    """Employees the user can see. ?assessable=1 adds allowed reviewer types and drops the rest."""
    scope = access.scope_employee_ids(con, user)
    where, params = access.scope_sql(scope, "e.id")
    assessable = q.get("assessable", ["0"])[0] == "1"
    if assessable:
        where, params = "e.status = 'ACTIVE'", []   # peers / upward reviews may sit outside view scope
    data = rows(con, """SELECT e.id, e.employee_no, e.full_name, e.outlet_id, e.department_id, e.position_code,
                        e.job_title, e.manager_id, o.name AS outlet_name, d.code AS department_code
                        FROM employees e JOIN outlets o ON o.id = e.outlet_id JOIN departments d ON d.id = e.department_id
                        WHERE %s ORDER BY e.full_name""" % where, params)
    if assessable:
        out = []
        for e in data:
            types = access.allowed_reviewer_types(con, user, e, scope)
            if types:
                e["reviewer_types"] = types
                out.append(e)
        return out
    return data


@route("GET", "/api/employees/:id")
def employee(con, user, q, body, args):
    eid = int(args["id"])
    scope = access.scope_employee_ids(con, user)
    if not access.in_scope(scope, eid):
        raise HttpError(403, "forbidden")
    e = one(con, """SELECT e.*, o.name AS outlet_name, o.country_code, d.code AS department_code, m.full_name AS manager_name
                    FROM employees e JOIN outlets o ON o.id = e.outlet_id JOIN departments d ON d.id = e.department_id
                    LEFT JOIN employees m ON m.id = e.manager_id WHERE e.id = ?""", (eid,))
    if not e:
        raise HttpError(404, "not_found")
    full = perms.has(con, user, "VIEW_ORG")    # others see released cycles only
    e["results_scope"] = "ALL" if full else "RELEASED"
    e["trend"] = analytics.trends(con, None, "Q", employee_id=eid, released_only=not full)["series"]
    hscope = access.happiness_scope(con, user)
    e["growth"] = growth.latest_for_employee(con, eid) if access.in_scope(hscope, eid) else None
    e["growth_visible"] = access.in_scope(hscope, eid)
    e["pipeline"] = rows(con, """SELECT p.*, c.year, c.period FROM talent_pipeline p JOIN review_cycles c ON c.id = p.cycle_id
                                 WHERE p.employee_id = ? ORDER BY c.start_date DESC""", (eid,)) \
        if eid != user["employee_id"] and access.can_manage_pipeline(con, user) else []
    e["org"] = orgchart.person(con, eid)
    # Section 2.0 Role Effectiveness history (official = manager review), kept apart from talent
    e["role_effectiveness"] = rows(con, """SELECT c.year, c.period, rs.role_set, rs.score, rs.level, a.id AS assessment_id
        FROM role_scores rs JOIN assessments a ON a.id = rs.assessment_id JOIN review_cycles c ON c.id = a.cycle_id
        WHERE a.employee_id = ? AND a.reviewer_type = 'MANAGER' AND a.status = 'SUBMITTED' AND a.superseded_by IS NULL
        AND (? OR c.results_released = 1)
        ORDER BY c.start_date, a.id""", (eid, 1 if full else 0))
    e["role_set"] = qn.role_set(e["position_code"], e["job_title"])
    import contribution
    e["contribution"] = contribution.profile(con, eid, released_only=not full)   # V3.1 panels 1-3, V3.2 section
    return e


# ---------------------------------------------------------------- admin settings
@route("GET", "/api/settings")
def get_settings(con, user, q, body, args):
    s = settings.all_settings(con)
    return {"anonymous": {g: s["anon." + g] == "1" for g in settings.ANON_GROUPS},
            "can_edit": settings.is_admin(con, user)}


@route("PUT", "/api/settings")
def put_settings(con, user, q, body, args):
    if not settings.is_admin(con, user):
        raise HttpError(403, "forbidden")
    vals = {"anon." + g: v for g, v in (body.get("anonymous") or {}).items()}
    bad = settings.update(con, user["id"], vals)
    if bad:
        raise HttpError(400, "invalid", {"keys": bad})
    audit.log(con, user["id"], "SETTINGS_CHANGED", "settings", None, vals)
    con.commit()
    return get_settings(con, user, q, body, args)


# ---------------------------------------------------------------- Org Chart module (visible to every signed-in user)
@route("GET", "/api/org/chart")
def org_chart(con, user, q, body, args):
    return orgchart.chart(con)


@route("GET", "/api/org/people/:id")
def org_person(con, user, q, body, args):
    p = orgchart.person(con, int(args["id"]))
    if not p:
        raise HttpError(404, "not_found")
    p["can_open_profile"] = access.in_scope(access.scope_employee_ids(con, user), p["id"])
    return p


@route("GET", "/api/employees/:id/360")
def employee_360(con, user, q, body, args):
    """360 comparison for one employee. Peer and subordinate raters are anonymous to the subject."""
    import three_sixty
    eid = int(args["id"])
    if not access.in_scope(access.scope_employee_ids(con, user), eid):
        raise HttpError(403, "forbidden")
    e = one(con, """SELECT e.id, e.full_name, e.employee_no, e.position_code, o.name AS outlet_name,
                    d.code AS department_code FROM employees e JOIN outlets o ON o.id = e.outlet_id
                    JOIN departments d ON d.id = e.department_id WHERE e.id = ?""", (eid,))
    if not e:
        raise HttpError(404, "not_found")
    cyc = int_arg(q, "cycle_id")
    if not perms.has(con, user, "VIEW_ORG"):
        rel = workflow.released_cycle_ids(con)
        if cyc and cyc not in rel:
            raise HttpError(403, "not_released")
        if not cyc:   # latest released cycle that has feedback for this person
            r = one(con, """SELECT c.id FROM review_cycles c JOIN assessments a ON a.cycle_id = c.id
                            WHERE a.employee_id = ? AND c.results_released = 1 ORDER BY c.start_date DESC LIMIT 1""", (eid,))
            cyc = r["id"] if r else -1
    rep = three_sixty.build_report(con, eid, cyc, user["employee_id"])
    if not perms.has(con, user, "VIEW_ORG"):
        rel = workflow.released_cycle_ids(con)
        rep["cycles"] = [c for c in rep.get("cycles", []) if c["id"] in rel]
        if not rep["cycles"]:
            rep = {"cycles": [], "cycle_id": None}
    rep["employee"] = e
    return rep


# ---------------------------------------------------------------- assessments
@route("GET", "/api/assessments")
def list_assessments(con, user, q, body, args):
    scope = access.scope_employee_ids(con, user)
    where, params = access.scope_sql(scope, "a.employee_id")
    where = "(%s OR a.reviewer_employee_id = ?)" % where
    params = params + [user["employee_id"]]
    cycle = int_arg(q, "cycle_id")
    if cycle:
        where += " AND a.cycle_id = ?"
        params.append(cycle)
    emp = int_arg(q, "employee_id")
    if emp:
        where += " AND a.employee_id = ?"
        params.append(emp)
    if not perms.has(con, user, "VIEW_ORG"):    # others' results: released cycles only
        where += " AND (a.reviewer_employee_id = ? OR c.results_released = 1)"
        params.append(user["employee_id"])
    where += " AND a.superseded_by IS NULL"
    limit = min(int_arg(q, "limit", 200), 1000)
    data = rows(con, """
        SELECT a.id, a.employee_id, a.reviewer_employee_id, a.reviewer_type, a.position_code, a.submitted_at,
               c.year, c.period, e.full_name AS employee_name, r.full_name AS reviewer_name, o.name AS outlet_name,
               d.code AS department_code, t.mindset, t.passion, t.ability, n.box_code, n.culture_risk
        FROM assessments a JOIN review_cycles c ON c.id = a.cycle_id
        JOIN employees e ON e.id = a.employee_id JOIN employees r ON r.id = a.reviewer_employee_id
        JOIN outlets o ON o.id = a.outlet_id JOIN departments d ON d.id = a.department_id
        LEFT JOIN talent_scores t ON t.assessment_id = a.id LEFT JOIN nine_box_results n ON n.assessment_id = a.id
        WHERE %s ORDER BY a.submitted_at DESC, a.id DESC LIMIT %d""" % (where, limit), params)
    anon = settings.anonymous_groups(con)
    for a in data:
        if access.hide_reviewer(user, a, anon):
            a["reviewer_name"] = None
            a["reviewer_employee_id"] = None
    return data


@route("GET", "/api/assessments/:id")
def get_assessment(con, user, q, body, args):
    a = assessments.detail(con, int(args["id"]))
    if not a:
        raise HttpError(404, "not_found")
    if not access.can_view_assessment(con, user, a):
        raise HttpError(403, "forbidden")
    if a["reviewer_employee_id"] != user["employee_id"] and not perms.has(con, user, "VIEW_ORG") \
            and not workflow.released(con, a["cycle_id"]):
        raise HttpError(403, "not_released")
    if access.hide_reviewer(user, a, settings.anonymous_groups(con)):
        a["reviewer_name"] = None
        a["reviewer_employee_id"] = None
    if a.get("growth") and not access.in_scope(access.happiness_scope(con, user), a["employee_id"]):
        a["growth"] = None   # happiness data follows its own, narrower permission rules
    return a


# Assessments are created only through assignments: /api/my/tasks/:id/submit (workflow.py).
# There is no live preview: the Nine-Box result is not shown while answering (V3.0 4.3).


# ---------------------------------------------------------------- dashboards
def latest_released_cycle_id(con):
    r = one(con, """SELECT c.id FROM review_cycles c WHERE c.results_released = 1 AND EXISTS
                    (SELECT 1 FROM assessments a WHERE a.cycle_id = c.id) ORDER BY c.start_date DESC LIMIT 1""")
    return r["id"] if r else None


def _cycle(con, q, user=None):
    c = int_arg(q, "cycle_id")
    if not c and user is not None and not perms.has(con, user, "VIEW_ORG"):
        c = latest_released_cycle_id(con)
    c = c or latest_cycle_id(con)
    if not c:
        raise HttpError(404, "no_cycles")
    if user is not None and not perms.has(con, user, "VIEW_ORG") and not workflow.released(con, c):
        raise HttpError(403, "not_released")    # team reports show published results only
    return c


def _by(q):
    by = q.get("by", ["outlet"])[0]
    if by not in ("outlet", "department", "country"):
        raise HttpError(400, "bad_parameter", {"param": "by"})
    return by


@route("GET", "/api/dashboard/distribution")
def dash_distribution(con, user, q, body, args):
    need_dash(con, user)
    return analytics.distribution(con, access.scope_employee_ids(con, user), _cycle(con, q, user), _by(q))


@route("GET", "/api/dashboard/culture")
def dash_culture(con, user, q, body, args):
    need_dash(con, user)
    return analytics.culture_heatmap(con, access.scope_employee_ids(con, user), _cycle(con, q, user), _by(q))


@route("GET", "/api/dashboard/pipeline")
def dash_pipeline(con, user, q, body, args):
    need_dash(con, user)
    return analytics.pipeline(con, access.scope_employee_ids(con, user), _cycle(con, q, user))


@route("GET", "/api/dashboard/risk")
def dash_risk(con, user, q, body, args):
    need_dash(con, user)
    return analytics.high_risk(con, access.scope_employee_ids(con, user), _cycle(con, q, user))


@route("GET", "/api/dashboard/trend")
def dash_trend(con, user, q, body, args):
    need_dash(con, user)
    grain = q.get("grain", ["Q"])[0]
    if grain not in ("Q", "H", "Y"):
        raise HttpError(400, "bad_parameter", {"param": "grain"})
    return analytics.trends(con, access.scope_employee_ids(con, user), grain,
                            released_only=not perms.has(con, user, "VIEW_ORG"))


@route("GET", "/api/dashboard/contribution")
def dash_contribution(con, user, q, body, args):
    """V3.2 8 Talent Contribution & Growth (+ V3.1 8.1, 8.3, 8.4). Authorised scope only."""
    need_dash(con, user)
    import contribution
    frag, params = access.scope_sql(access.scope_employee_ids(con, user), "a.employee_id")
    cyc = int_arg(q, "cycle_id") if (q.get("cycle_id") or [""])[0] != "all" else None
    if (q.get("cycle_id") or [""])[0] != "all":
        cyc = _cycle(con, q, user)
    _s, hok = access.happiness_aggregate_scope(con, user)
    return contribution.dashboard(con, frag, params, q, cyc, hok, access.HAPPINESS_MIN_GROUP)


# ---------------------------------------------------------------- personal happiness dashboards
def _hscope(con, user):
    """Aggregated happiness analytics: HAPPINESS_AGGREGATE only, groups below the minimum are hidden."""
    scope, ok = access.happiness_aggregate_scope(con, user)
    if not ok:
        raise HttpError(403, "forbidden")
    return access.scope_sql(scope, "a.employee_id")


def _suppress(d, key="groups"):
    """Privacy: hide any group with fewer than HAPPINESS_MIN_GROUP people."""
    m = access.HAPPINESS_MIN_GROUP
    def hide(g):
        if (g.get("n") or 0) < m:
            for k in ("satisfaction", "progress", "high_priority", "improved_pct", "declined_pct", "change",
                      "current", "target"):
                if k in g:
                    g[k] = {c: None for c in g[k]}
            if "moving_up" in g:
                g["moving_up"] = None
            g["suppressed"] = True
    for g in d.get(key, []):
        hide(g)
    for k in ("org", "total"):
        if isinstance(d.get(k), dict):
            hide(d[k])
    d["min_group"] = m
    return d


def _hcycle(con, q):
    c = int_arg(q, "cycle_id")
    if c:
        return c
    r = one(con, """SELECT c.id FROM review_cycles c JOIN assessments a ON a.cycle_id = c.id
                    JOIN growth_profiles g ON g.assessment_id = a.id ORDER BY c.start_date DESC LIMIT 1""")
    if not r:
        raise HttpError(404, "no_cycles")
    return r["id"]


@route("GET", "/api/happiness/heatmap")
def h_heatmap(con, user, q, body, args):
    by = q.get("by", ["department"])[0]
    if by not in ("outlet", "department", "position", "country"):
        raise HttpError(400, "bad_parameter", {"param": "by"})
    frag, params = _hscope(con, user)
    return _suppress(growth.heatmap(con, frag, params, q, _hcycle(con, q), by))


@route("GET", "/api/happiness/trend")
def h_trend(con, user, q, body, args):
    grain = q.get("grain", ["Q"])[0]
    if grain not in ("Q", "H", "Y"):
        raise HttpError(400, "bad_parameter", {"param": "grain"})
    frag, params = _hscope(con, user)
    return _suppress(growth.trend(con, frag, params, q, grain), "series")


@route("GET", "/api/happiness/interests")
def h_interests(con, user, q, body, args):
    frag, params = _hscope(con, user)
    d = growth.interests(con, frag, params, q, _hcycle(con, q))
    if d["n"] < access.HAPPINESS_MIN_GROUP:
        d = {k: ([] if isinstance(v, list) else v) for k, v in d.items()}
        d["suppressed"] = True
    d["min_group"] = access.HAPPINESS_MIN_GROUP
    return d


@route("GET", "/api/happiness/mastery")
def h_mastery(con, user, q, body, args):
    frag, params = _hscope(con, user)
    return _suppress(growth.mastery(con, frag, params, q, _hcycle(con, q)))


# ---------------------------------------------------------------- pipeline & turnover risk input
@route("POST", "/api/pipeline")
def add_pipeline(con, user, q, body, args):
    if not access.can_manage_pipeline(con, user):
        raise HttpError(403, "forbidden")
    scope = access.scope_employee_ids(con, user)
    errs = {}
    eid = body.get("employee_id")
    if not eid or not access.in_scope(scope, int(eid)) or int(eid) == user["employee_id"]:
        errs["employee_id"] = "required"
    if body.get("target_role") not in qn.PIPELINE_ROLES:
        errs["target_role"] = "required"
    if body.get("readiness") not in qn.READINESS:
        errs["readiness"] = "required"
    succ = body.get("successor_for_id") or None
    if body.get("target_role") in ("COO_SUCCESSOR", "CMO_SUCCESSOR"):   # successor for the current COO / CMO
        holder = one(con, "SELECT id FROM employees WHERE job_title = ? AND status = 'ACTIVE'",
                     (body["target_role"].split("_")[0],))
        succ = holder["id"] if holder else None
    if body.get("target_role") == "SUCCESSOR" and not succ:
        errs["successor_for_id"] = "required"
    cycle = body.get("cycle_id")
    if not one(con, "SELECT id FROM review_cycles WHERE id = ?", (cycle,)):
        errs["cycle_id"] = "required"
    if errs:
        raise HttpError(400, "validation", {"errors": errs})
    con.execute("""INSERT INTO talent_pipeline(cycle_id, employee_id, target_role, readiness, successor_for_id,
                   nominated_by_user_id, updated_at) VALUES (?,?,?,?,?,?,?)
                   ON CONFLICT(cycle_id, employee_id, target_role) DO UPDATE SET readiness = excluded.readiness,
                   successor_for_id = excluded.successor_for_id, nominated_by_user_id = excluded.nominated_by_user_id,
                   updated_at = excluded.updated_at""",
                (cycle, eid, body["target_role"], body["readiness"],
                 succ if body["target_role"] in ("SUCCESSOR", "COO_SUCCESSOR", "CMO_SUCCESSOR") else None,
                 user["id"], now()))
    con.commit()
    return {"ok": True}


@route("DELETE", "/api/pipeline/:id")
def del_pipeline(con, user, q, body, args):
    p = one(con, "SELECT * FROM talent_pipeline WHERE id = ?", (int(args["id"]),))
    if not p:
        raise HttpError(404, "not_found")
    if not access.can_manage_pipeline(con, user) or not access.in_scope(access.scope_employee_ids(con, user), p["employee_id"]):
        raise HttpError(403, "forbidden")
    con.execute("DELETE FROM talent_pipeline WHERE id = ?", (p["id"],))
    con.commit()
    return {"ok": True}


@route("POST", "/api/turnover-risk")
def set_turnover(con, user, q, body, args):
    if not access.can_manage_pipeline(con, user):
        raise HttpError(403, "forbidden")
    eid = body.get("employee_id")
    scope = access.scope_employee_ids(con, user)
    if not eid or not access.in_scope(scope, int(eid)) or int(eid) == user["employee_id"] \
            or body.get("level") not in qn.TURNOVER_RISK \
            or not one(con, "SELECT id FROM review_cycles WHERE id = ?", (body.get("cycle_id"),)):
        raise HttpError(400, "validation", {"errors": {"form": "required"}})
    con.execute("""INSERT INTO turnover_risk(cycle_id, employee_id, level, updated_by_user_id, updated_at)
                   VALUES (?,?,?,?,?) ON CONFLICT(cycle_id, employee_id) DO UPDATE SET level = excluded.level,
                   updated_by_user_id = excluded.updated_by_user_id, updated_at = excluded.updated_at""",
                (body["cycle_id"], eid, body["level"], user["id"], now()))
    con.commit()
    return {"ok": True}


# ---------------------------------------------------------------- AI / BI export
@route("GET", "/api/export/assessments")
def export_flat(con, user, q, body, args):
    """Flat, structured rows (one per submitted assessment) for analytics / future AI modules."""
    need(con, user, "EXPORT")
    where, params = access.scope_sql(access.scope_employee_ids(con, user), "employee_id")
    out = rows(con, "SELECT * FROM v_assessment_flat WHERE %s ORDER BY assessment_id" % where, params)
    audit.log(con, user["id"], "EXPORT", "assessments_flat", None, {"rows": len(out)})
    con.commit()
    return out


# ---------------------------------------------------------------- HTTP plumbing
def dispatch(method, raw_path, auth_header="", body_bytes=b""):
    """Run one API request and return (status, payload). Used by the HTTP server below and,
    unchanged, by the in-browser build (docs/, Pyodide) so both behave identically."""
    url = urlparse(raw_path)
    fn, auth, args = match(method, url.path)
    if not fn:
        return 404, {"error": "not_found"}
    body = {}
    if body_bytes:
        try:
            body = json.loads(body_bytes.decode("utf-8") or "{}")
        except ValueError:
            return 400, {"error": "bad_json"}
    with LOCK:
        try:
            user = None
            if auth:
                tok = (auth_header or "").replace("Bearer ", "", 1).strip()
                uid = authn.session_user_id(CON, tok)
                user = access.load_user(CON, uid) if uid else None
                if not user:
                    return 401, {"error": "unauthenticated"}
                user["_token"] = tok
                user["_caps"] = perms.effective(CON, user)
            return 200, fn(CON, user, parse_qs(url.query), body, args)
        except HttpError as e:
            CON.rollback()
            return e.status, dict({"error": e.code}, **e.extra)
        except Exception as e:  # pragma: no cover
            CON.rollback()
            import traceback
            traceback.print_exc()
            return 500, {"error": "server_error", "detail": str(e)}


def open_db(path, seed_if_empty=False):
    global CON
    CON = connect(path)
    init_schema(CON)
    if seed_if_empty and not one(CON, "SELECT id FROM employees LIMIT 1"):
        import seed
        seed.run(CON)
    return CON


from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer  # noqa: E402


class Handler(BaseHTTPRequestHandler):
    server_version = "OMITalent/1.0"

    def log_message(self, fmt, *a):
        sys.stderr.write("%s %s\n" % (self.command, self.path))

    def _send(self, status, payload, ctype="application/json; charset=utf-8"):
        data = payload if isinstance(payload, bytes) else json.dumps(payload, ensure_ascii=False).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(len(data)))
        self.send_header("Cache-Control", "no-store")
        self.send_header("X-Content-Type-Options", "nosniff")
        self.end_headers()
        self.wfile.write(data)

    def _api(self, method):
        n = int(self.headers.get("Content-Length") or 0)
        status, payload = dispatch(method, self.path, self.headers.get("Authorization") or "",
                                   self.rfile.read(n) if n else b"")
        return self._send(status, payload)

    def _static(self):
        path = urlparse(self.path).path
        if path in ("", "/"):
            path = "/index.html"
        full = os.path.realpath(os.path.join(WEB_DIR, path.lstrip("/")))
        if not full.startswith(os.path.realpath(WEB_DIR)) or not os.path.isfile(full):
            full = os.path.join(WEB_DIR, "index.html")
        ctype = mimetypes.guess_type(full)[0] or "application/octet-stream"
        if ctype.startswith("text/") or ctype.endswith("javascript"):
            ctype += "; charset=utf-8"
        with open(full, "rb") as f:
            self._send(200, f.read(), ctype)

    def do_GET(self):
        if self.path.startswith("/api/"):
            return self._api("GET")
        return self._static()

    def do_POST(self):
        return self._api("POST")

    def do_PUT(self):
        return self._api("PUT")

    def do_DELETE(self):
        return self._api("DELETE")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--port", type=int, default=8860)
    ap.add_argument("--host", default="127.0.0.1")
    ap.add_argument("--db", default=os.path.join(ROOT, "data", "omi.db"))
    ap.add_argument("--seed", action="store_true", help="load demo data if the database is empty")
    ap.add_argument("--demo", action="store_true", help="password-free account picker (never in production)")
    ap.add_argument("--set-password", metavar="EMPLOYEE_NO", help="set a password for one employee and exit")
    a = ap.parse_args()
    global DEMO
    DEMO = a.demo
    if a.set_password:
        import getpass
        open_db(a.db)
        u = one(CON, "SELECT u.id FROM users u JOIN employees e ON e.id = u.employee_id WHERE e.employee_no = ?",
                (a.set_password,))
        if not u:
            sys.exit("unknown employee number")
        pw = getpass.getpass("New password (10+ characters, letters and digits): ")
        if not authn.password_ok(pw):
            sys.exit("password too weak")
        CON.execute("UPDATE users SET password_hash = ? WHERE id = ?", (authn.hash_password(pw), u["id"]))
        audit.log(CON, None, "PASSWORD_SET", "user", u["id"], {"cli": True})
        CON.commit()
        print("password set")
        return
    os.makedirs(os.path.dirname(os.path.abspath(a.db)), exist_ok=True)
    open_db(a.db, a.seed)
    mimetypes.add_type("text/javascript", ".js")
    print("OMI Talent Rating System on http://%s:%d" % (a.host, a.port), flush=True)
    ThreadingHTTPServer((a.host, a.port), Handler).serve_forever()


if __name__ == "__main__":
    main()
