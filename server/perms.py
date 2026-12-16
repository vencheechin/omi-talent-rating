"""V3.0 permission levels and capabilities.

A person has ONE permission level (users.perm_level). The level gives default capabilities; each
capability can be granted or removed for that person (user_capabilities), so CEO, COO and CMO can be
configured independently. Job title never grants anything by itself, and new users start as EMPLOYEE
(minimum access).

Data scope (whose records someone may see) still comes from the organisation: reporting lines and the
departments they lead (access.py). VIEW_ORG widens that scope to the whole organisation.
"""
from db import rows, one, now

LEVELS = ["SUPER_ADMIN", "HQ_ADMIN", "CEO", "COO", "CMO", "DIC", "AREA_MANAGER", "OIC", "EMPLOYEE"]

CAPS = [
    "ADMIN_PORTAL",          # open the Admin Portal
    "VIEW_ORG",              # organisation-wide data (otherwise: own organisational scope)
    "TEAM_REPORTS",          # dashboards for their own scope
    "MANAGE_EMPLOYEES",      # add / edit / import / deactivate employees, reporting lines
    "MANAGE_ASSESSMENTS",    # cycles, reviewer assignments, reminders, reopen, close, release results
    "CALIBRATE",             # record final calibrated Nine-Box decisions
    "EXPORT",                # CSV / Excel exports (still limited to their scope)
    "VIEW_CONFIG",           # question and scoring configuration (read only)
    "MANAGE_SETTINGS",       # reviewer anonymity and other system settings
    "MANAGE_PERMISSIONS",    # change permission levels and capabilities
    "HAPPINESS_AGGREGATE",   # aggregated Personal Happiness analytics (never individual answers)
    "VIEW_AUDIT",            # read the audit log
]

_EXEC = {"ADMIN_PORTAL", "VIEW_ORG", "TEAM_REPORTS", "MANAGE_EMPLOYEES", "MANAGE_ASSESSMENTS", "CALIBRATE",
         "EXPORT", "VIEW_CONFIG", "MANAGE_SETTINGS", "HAPPINESS_AGGREGATE", "VIEW_AUDIT"}
DEFAULTS = {
    "SUPER_ADMIN": set(CAPS),
    "HQ_ADMIN": set(CAPS) - {"MANAGE_PERMISSIONS"},
    "CEO": set(_EXEC),
    "COO": set(_EXEC),
    "CMO": {"TEAM_REPORTS"},
    "DIC": {"TEAM_REPORTS"},
    "AREA_MANAGER": {"TEAM_REPORTS"},
    "OIC": set(),
    "EMPLOYEE": set(),
}

# Level suggested for existing users when the column is first added (organisation role -> level)
FROM_ROLE = {"CEO": "CEO", "COO": "COO", "DIC": "DIC", "DEPT_MANAGER": "DIC", "MANAGER": "OIC", "EMPLOYEE": "EMPLOYEE"}


def overrides(con, user_id):
    return {r["capability"]: bool(r["allowed"]) for r in
            rows(con, "SELECT capability, allowed FROM user_capabilities WHERE user_id = ?", (user_id,))}


def effective(con, user):
    caps = set(DEFAULTS.get(user.get("perm_level") or "EMPLOYEE", set()))
    for c, ok in overrides(con, user["id"]).items():
        (caps.add if ok else caps.discard)(c)
    return caps


def caps_of(con, user):
    if "_caps" not in user:
        user["_caps"] = effective(con, user)
    return user["_caps"]


def has(con, user, cap):
    return cap in caps_of(con, user)


def set_level(con, actor, user_id, level, reason=""):
    import audit
    if level not in LEVELS:
        raise ValueError("level")
    old = one(con, "SELECT perm_level FROM users WHERE id = ?", (user_id,))
    con.execute("UPDATE users SET perm_level = ? WHERE id = ?", (level, user_id))
    audit.log(con, actor, "PERMISSION_LEVEL", "user", user_id, {"from": old and old["perm_level"], "to": level,
                                                                   "reason": reason})


def set_cap(con, actor, user_id, cap, allowed, reason=""):
    """allowed: True (grant), False (remove) or None (back to the level default)."""
    import audit
    if cap not in CAPS:
        raise ValueError("capability")
    if allowed is None:
        con.execute("DELETE FROM user_capabilities WHERE user_id = ? AND capability = ?", (user_id, cap))
    else:
        con.execute("""INSERT INTO user_capabilities(user_id, capability, allowed, updated_by, updated_at)
                       VALUES (?,?,?,?,?) ON CONFLICT(user_id, capability) DO UPDATE SET allowed = excluded.allowed,
                       updated_by = excluded.updated_by, updated_at = excluded.updated_at""",
                    (user_id, cap, int(bool(allowed)), actor, now()))
    audit.log(con, actor, "PERMISSION_CAPABILITY", "user", user_id, {"capability": cap, "allowed": allowed,
                                                                        "reason": reason})
