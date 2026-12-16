"""Admin settings (CEO / COO). Currently: whether each reviewer group is shown by name or
anonymously to the person being reviewed.

    anon.PEER           same level        (default: anonymous)
    anon.DIRECT_REPORT  subordinate       (default: anonymous)
    anon.MANAGER        superior          (default: named)

Self is always the person themself. Managers and HQ in scope always see names: anonymity only
applies to what the person being reviewed sees.
"""
from db import now, rows

ANON_GROUPS = ["PEER", "DIRECT_REPORT", "MANAGER"]
DEFAULTS = {"anon.PEER": "1", "anon.DIRECT_REPORT": "1", "anon.MANAGER": "0"}
def is_admin(con, user):
    """May change system settings (V3.0 capability MANAGE_SETTINGS)."""
    import perms
    return perms.has(con, user, "MANAGE_SETTINGS")


def all_settings(con):
    out = dict(DEFAULTS)
    out.update({r["key"]: r["value"] for r in rows(con, "SELECT key, value FROM app_settings")})
    return out


def anonymous_groups(con):
    s = all_settings(con)
    return {g for g in ANON_GROUPS if s.get("anon." + g) == "1"}


def update(con, user_id, values):
    """values: {"anon.PEER": true/false, ...}. Returns list of invalid keys."""
    bad = [k for k in values if k not in DEFAULTS]
    if bad:
        return bad
    for k, v in values.items():
        con.execute("INSERT OR REPLACE INTO app_settings(key, value, updated_by_user_id, updated_at) VALUES (?,?,?,?)",
                    (k, "1" if v in (True, 1, "1", "true") else "0", user_id, now()))
    con.commit()
    return []
