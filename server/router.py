"""Route table shared by app.py and the V3.0 modules (admin_api.py, workflow.py)."""
import perms

class HttpError(Exception):
    def __init__(self, status, code, extra=None):
        super().__init__(code)
        self.status, self.code, self.extra = status, code, extra or {}


ROUTES = []


def route(method, pattern, auth=True):
    parts = pattern.strip("/").split("/")
    def deco(fn):
        ROUTES.append((method, parts, auth, fn))
        return fn
    return deco


def match(method, path):
    segs = path.strip("/").split("/")
    for m, parts, auth, fn in ROUTES:
        if m != method or len(parts) != len(segs):
            continue
        args = {}
        for p, s in zip(parts, segs):
            if p.startswith(":"):
                args[p[1:]] = s
            elif p != s:
                break
        else:
            return fn, auth, args
    return None, None, None


def int_arg(q, name, default=None):
    v = q.get(name, [None])[0]
    try:
        return int(v) if v not in (None, "") else default
    except ValueError:
        raise HttpError(400, "bad_parameter", {"param": name})




def need(con, user, cap):
    """Server-side permission check (V3.0 section 7): every protected handler calls this."""
    if not perms.has(con, user, cap):
        raise HttpError(403, "forbidden")
