"""Data scope: whose records a signed-in person may see.

Scope follows the organisation (V3.0 keeps this separate from admin permissions):
EMPLOYEE      own records only
MANAGER       self + whole downline
DEPT_MANAGER  own department incl. sub-departments (+ granted departments/outlets)
DIC           granted departments and outlets
Anyone with the VIEW_ORG capability (perms.py) sees the whole organisation.
Every API handler checks this on the server; hiding a button is never the only control.
"""
import orgchart
import perms
from db import rows, one


def load_user(con, user_id):
    return one(con, """
        SELECT u.id, u.role, u.preferred_lang, u.employee_id, e.full_name, e.manager_id,
               e.department_id, e.outlet_id, e.position_code, e.job_title, u.perm_level, u.must_change_password
        FROM users u JOIN employees e ON e.id = u.employee_id WHERE u.id = ?""", (user_id,))


_downline = orgchart.downline   # reporting lines come from the Org Chart module


def _units(con, unit_ids):
    """Granted / own departments include their sub-departments (Org Chart hierarchy)."""
    out = set()
    for d in unit_ids:
        out |= orgchart.unit_and_below(con, d)
    return out


def scope_employee_ids(con, user):
    """Set of employee ids the user may see, or None for everyone."""
    role = user["role"]
    if perms.has(con, user, "VIEW_ORG"):
        return None
    ids = {user["employee_id"]}
    if role == "EMPLOYEE":
        return ids
    ids |= _downline(con, user["employee_id"])
    grants = rows(con, "SELECT scope_type, scope_id FROM user_scopes WHERE user_id = ?", (user["id"],))
    depts = {g["scope_id"] for g in grants if g["scope_type"] == "DEPARTMENT"}
    outlets = {g["scope_id"] for g in grants if g["scope_type"] == "OUTLET"}
    if role == "DEPT_MANAGER":
        depts.add(user["department_id"])
    ids |= orgchart.employees_in_units(con, _units(con, depts))
    for o in outlets:
        ids |= {r["id"] for r in rows(con, "SELECT id FROM employees WHERE outlet_id = ?", (o,))}
    return ids


def in_scope(scope, emp_id):
    return scope is None or emp_id in scope


def scope_sql(scope, column="employee_id"):
    """SQL fragment + params restricting `column` to the scope."""
    if scope is None:
        return "1=1", []
    ids = sorted(scope)
    if not ids:
        return "1=0", []
    return "%s IN (%s)" % (column, ",".join("?" * len(ids))), ids


def happiness_scope(con, user):
    """V3.0 4.5: individual Personal Happiness answers are confidential to the employee. Managers do
    not get access. HQ analyses aggregated results only (happiness_aggregate_scope)."""
    return {user["employee_id"]}


# Aggregated happiness: a group smaller than this is not shown (privacy)
HAPPINESS_MIN_GROUP = 5


def happiness_aggregate_scope(con, user):
    """Whose answers may be included in AGGREGATED happiness analytics (never shown one by one)."""
    if not perms.has(con, user, "HAPPINESS_AGGREGATE"):
        return None, False
    return scope_employee_ids(con, user), True


def can_view_dashboards(con, user):
    return perms.has(con, user, "TEAM_REPORTS") or perms.has(con, user, "VIEW_ORG")


def can_manage_pipeline(con, user):
    return can_view_dashboards(con, user)


def allowed_reviewer_types(con, user, emp, scope=None):
    """Which reviewer types this user may submit for employee `emp` (dict row)."""
    me = user["employee_id"]
    out = []
    if emp["id"] == me:
        return ["SELF"]
    if emp["manager_id"] == me:
        out.append("MANAGER")
    elif user["role"] in ("DEPT_MANAGER", "DIC", "COO", "CEO"):
        if scope is None:
            scope = scope_employee_ids(con, user)
        if in_scope(scope, emp["id"]):
            out.append("MANAGER")
    if emp["id"] == user["manager_id"]:
        out.append("DIRECT_REPORT")   # upward review of my own manager
    elif emp["outlet_id"] == user["outlet_id"] or emp["department_id"] == user["department_id"]:
        out.append("PEER")
    return out


def can_view_assessment(con, user, a, scope=None):
    if a["reviewer_employee_id"] == user["employee_id"] or a["employee_id"] == user["employee_id"]:
        return True
    if user["role"] == "EMPLOYEE" and not perms.has(con, user, "VIEW_ORG"):
        return False
    if scope is None:
        scope = scope_employee_ids(con, user)
    return in_scope(scope, a["employee_id"])


def hide_reviewer(user, a, anon_groups):
    """The person being reviewed sees the reviewer's name only for groups the admin set to "named"
    (settings.anonymous_groups). Everyone else with access sees names."""
    return a["employee_id"] == user["employee_id"] and a["reviewer_type"] in anon_groups
