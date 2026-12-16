"""Authentication (V3.0 section 7).

Production: sign in with employee number + password. Passwords are stored as PBKDF2-SHA256 hashes
(stdlib hashlib), sessions are random tokens that expire after SESSION_HOURS, and repeated failed
attempts for one account are slowed down. Company SSO can replace /api/login later; everything after
sign-in (tokens, permission checks on every request) stays the same.

Demo mode (public GitHub Pages demo, or `--demo`): the account picker signs in without a password.
"""
import hashlib
import hmac
import secrets
from datetime import datetime, timedelta, timezone

from db import now, one

ITERATIONS = 200_000
SESSION_HOURS = 12
MAX_FAILURES = 5          # per account within FAILURE_WINDOW_MIN, then refused until the window passes
FAILURE_WINDOW_MIN = 15
_failures = {}            # employee_no -> [timestamps]


def hash_password(pw, salt=None, iterations=ITERATIONS):
    salt = salt or secrets.token_hex(16)
    h = hashlib.pbkdf2_hmac("sha256", pw.encode("utf-8"), salt.encode("ascii"), iterations).hex()
    return "pbkdf2_sha256$%d$%s$%s" % (iterations, salt, h)


def verify_password(pw, stored):
    try:
        algo, it, salt, h = stored.split("$")
    except (AttributeError, ValueError):
        return False
    if algo != "pbkdf2_sha256":
        return False
    return hmac.compare_digest(hash_password(pw, salt, int(it)).split("$")[3], h)


def password_ok(pw):
    """Minimum rule for passwords set by people: 10+ characters with letters and digits."""
    return isinstance(pw, str) and len(pw) >= 10 and any(c.isalpha() for c in pw) and any(c.isdigit() for c in pw)


def temporary_password():
    return secrets.token_urlsafe(9) + "7a"


def _now():
    return datetime.now(timezone.utc)


def throttled(key):
    cutoff = _now() - timedelta(minutes=FAILURE_WINDOW_MIN)
    _failures[key] = [t for t in _failures.get(key, []) if t > cutoff]
    return len(_failures[key]) >= MAX_FAILURES


def failed(key):
    _failures.setdefault(key, []).append(_now())


def new_session(con, user_id):
    token = secrets.token_urlsafe(32)
    con.execute("INSERT INTO sessions(token, user_id, created_at) VALUES (?,?,?)", (token, user_id, now()))
    return token


def session_user_id(con, token):
    s = one(con, "SELECT user_id, created_at FROM sessions WHERE token = ?", (token,)) if token else None
    if not s:
        return None
    try:
        created = datetime.strptime(s["created_at"], "%Y-%m-%dT%H:%M:%SZ").replace(tzinfo=timezone.utc)
    except ValueError:
        return None
    if _now() - created > timedelta(hours=SESSION_HOURS):
        con.execute("DELETE FROM sessions WHERE token = ?", (token,))
        return None
    return s["user_id"]
