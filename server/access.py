"""Role-based data scope.

EMPLOYEE      own assessments only
MANAGER       self + whole downline (assesses direct reports)
DEPT_MANAGER  own department (+ any granted departments/outlets)
DIC           granted departments and outlets
COO           organisation-wide (read)
CEO           full access
"""
from db import rows, one

ALL_ACCESS = ("COO", "CEO")


def load_user(con, user_id):
    return one(con, """
        SELECT u.id, u.role, u.preferred_lang, u.employee_id, e.full_name, e.manager_id,
               e.department_id, e.outlet_id, e.position_code
        FROM users u JOIN employees e ON e.id = u.employee_id WHERE u.id = ?""", (user_id,))


def _downline(con, emp_id):
    out = set()
    frontier = [emp_id]
    while frontier:
        q = ",".join("?" * len(frontier))
        kids = [r["id"] for r in rows(con, "SELECT id FROM employees WHERE manager_id IN (%s)" % q, frontier)]
        kids = [k for k in kids if k not in out]
        out.update(kids)
        frontier = kids
    return out


def scope_employee_ids(con, user):
    """Set of employee ids the user may see, or None for everyone."""
    role = user["role"]
    if role in ALL_ACCESS:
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
    for d in depts:
        ids |= {r["id"] for r in rows(con, "SELECT id FROM employees WHERE department_id = ?", (d,))}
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
    """Personal Happiness data is more private than talent data:
    Employee = self; Manager = self + DIRECT reports only; Department Manager / DIC = their
    department(s) (own + granted departments); COO / CEO = organisation."""
    role = user["role"]
    if role in ALL_ACCESS:
        return None
    ids = {user["employee_id"]}
    if role == "EMPLOYEE":
        return ids
    ids |= {r["id"] for r in rows(con, "SELECT id FROM employees WHERE manager_id = ?", (user["employee_id"],))}
    if role in ("DEPT_MANAGER", "DIC"):
        depts = {user["department_id"]} | {g["scope_id"] for g in rows(
            con, "SELECT scope_id FROM user_scopes WHERE user_id = ? AND scope_type = 'DEPARTMENT'", (user["id"],))}
        for d in depts:
            ids |= {r["id"] for r in rows(con, "SELECT id FROM employees WHERE department_id = ?", (d,))}
    return ids


def can_view_dashboards(user):
    return user["role"] != "EMPLOYEE"


def can_manage_pipeline(user):
    return user["role"] != "EMPLOYEE"


def allowed_reviewer_types(con, user, emp, scope=None):
    """Which reviewer types this user may submit for employee `emp` (dict row)."""
    me = user["employee_id"]
    out = []
    if emp["id"] == me:
        return ["SELF"]
    if emp["manager_id"] == me:
        out.append("MANAGER")
    elif user["role"] in ("DEPT_MANAGER", "DIC", "COO", "CEO"):
        if scope is None and user["role"] not in ALL_ACCESS:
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
    if user["role"] == "EMPLOYEE":
        return False
    if scope is None and user["role"] not in ALL_ACCESS:
        scope = scope_employee_ids(con, user)
    return in_scope(scope, a["employee_id"])


def hide_reviewer(user, a):
    """Peer and upward reviews are anonymous to the person being reviewed."""
    return a["employee_id"] == user["employee_id"] and a["reviewer_type"] in ("PEER", "DIRECT_REPORT")
