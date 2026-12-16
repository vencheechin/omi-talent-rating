"""Audit log (V3.0 section 7): append-only record of sensitive actions.

Logged: assessment submissions, permission changes, reopened assessments, score overrides,
calibration decisions, data exports and administrative changes. Rows are never updated or deleted.
"""
import json

from db import now, rows

ACTIONS = ["ASSESSMENT_SUBMITTED", "ASSESSMENT_REOPENED", "PERMISSION_LEVEL", "PERMISSION_CAPABILITY",
           "CALIBRATION", "SCORE_OVERRIDE", "EXPORT", "EMPLOYEE_CREATED", "EMPLOYEE_UPDATED", "EMPLOYEE_IMPORT",
           "CYCLE_CREATED", "CYCLE_UPDATED", "REVIEWERS_ASSIGNED", "REMINDER_SENT", "RESULTS_RELEASED",
           "SETTINGS_CHANGED", "PASSWORD_SET", "DEVELOPMENT_UPDATED", "LOGIN"]


def log(con, user_id, action, target_type=None, target_id=None, detail=None):
    con.execute("INSERT INTO audit_log(at, user_id, action, target_type, target_id, detail_json) VALUES (?,?,?,?,?,?)",
                (now(), user_id, action, target_type, None if target_id is None else str(target_id),
                 json.dumps(detail, ensure_ascii=False) if detail is not None else None))


def recent(con, limit=200, action=None):
    where, params = ("WHERE l.action = ?", [action]) if action else ("", [])
    out = rows(con, """SELECT l.*, e.full_name AS user_name FROM audit_log l
                       LEFT JOIN users u ON u.id = l.user_id LEFT JOIN employees e ON e.id = u.employee_id
                       %s ORDER BY l.id DESC LIMIT %d""" % (where, int(limit)), params)
    for r in out:
        r["detail"] = json.loads(r.pop("detail_json") or "null")
    return out
