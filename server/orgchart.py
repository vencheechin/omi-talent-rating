"""Org Chart module: the single source of truth for organisation structure.

Owns: org units (company / department / sub-department, in the `departments` table), reporting
lines (employees.manager_id), functions and who is In-Charge / 2nd In-Charge / Successor.
Master data: the separate OMI Org Chart system (Desktop/Claude Folder/OMI Org Chart, data/org_chart.json),
which every OMI ERP module reads. org/org_chart.json is this module's synced copy, used where the master is
not reachable (the GitHub Pages build, another computer). Refresh it with:  python3 server/orgchart.py --sync
(tools/build_pages.py does this before every build). Never edit org/org_chart.json by hand.

Other modules (talent assessments, 360, Personal Happiness, dashboards, future apps) must read
structure through the helpers here, not by walking tables themselves:

    unit_and_below(con, unit_id)   ids of a unit and all its sub-units
    downline(con, emp_id)          everyone reporting to a person, directly or indirectly
    direct_reports(con, emp_id)    direct reports only
    chain(con, emp_id)             manager, manager's manager, ... up to the CEO
    responsibilities(con, emp_id)  functions a person is in charge of / 2nd / successor for
    chart(con)                     the whole chart for display or export

Re-import after the master changes:  python3 server/orgchart.py --sync --db data/omi.db
"""
import json
import os

from db import ROOT, one, rows

COPY_FILE = os.path.join(ROOT, "org", "org_chart.json")   # synced copy (shipped with the online build)
# The master, in the OMI Org Chart system. OMI_ORG_CHART overrides where it lives.
MASTER_FILE = os.environ.get("OMI_ORG_CHART") or os.path.normpath(
    os.path.join(ROOT, "..", "..", "OMI Org Chart", "data", "org_chart.json"))
CHART_FILE = MASTER_FILE if os.path.isfile(MASTER_FILE) else COPY_FILE


def sync_copy(master=MASTER_FILE, copy=COPY_FILE):
    """Copy the master chart into org/org_chart.json after the Org Chart system's own checks pass.
    Returns True if the copy changed, False if it was already current, None if the master isn't here."""
    if not os.path.isfile(master):
        return None
    with open(master, encoding="utf-8") as f:
        text = f.read()
    data = json.loads(text)
    lib = os.path.join(os.path.dirname(os.path.dirname(master)), "server")
    if os.path.isfile(os.path.join(lib, "omi_org.py")):   # validate with the master's own rules
        import importlib.util
        spec = importlib.util.spec_from_file_location("omi_org", os.path.join(lib, "omi_org.py"))
        mod = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(mod)
        errors = mod.validate(data)
        if errors:
            raise ValueError("The master org chart has problems; fix them in the OMI Org Chart system first:\n  "
                             + "\n  ".join(errors))
    old = open(copy, encoding="utf-8").read() if os.path.isfile(copy) else None
    if old == text:
        return False
    with open(copy, "w", encoding="utf-8") as f:
        f.write(text)
    return True
SLOTS = {"in_charge": "IN_CHARGE", "second": "SECOND", "successor": "SUCCESSOR"}


def load_file(path=CHART_FILE):
    with open(path, encoding="utf-8") as f:
        return json.load(f)


# ---------------------------------------------------------------- import (upsert by code / employee_no)
def import_chart(con, data, home_outlet_id, outlets=None):
    """Create or update units, people, reporting lines and responsibilities. Returns {key: employee_id}.
    Employees not in the file (e.g. outlet teams) are left untouched."""
    unit_id = {}
    for seq, u in enumerate(data["units"]):
        r = one(con, "SELECT id FROM departments WHERE code = ?", (u["code"],))
        if r:
            con.execute("UPDATE departments SET kind = ?, tone = ?, seq = ?, active = 1 WHERE id = ?",
                        (u["kind"], u.get("tone"), seq, r["id"]))
            unit_id[u["code"]] = r["id"]
        else:
            unit_id[u["code"]] = con.execute("INSERT INTO departments(code, kind, tone, seq) VALUES (?,?,?,?)",
                                             (u["code"], u["kind"], u.get("tone"), seq)).lastrowid
    for u in data["units"]:
        con.execute("UPDATE departments SET parent_id = ? WHERE id = ?",
                    (unit_id.get(u["parent"]), unit_id[u["code"]]))

    emp = {}
    for p in data["people"]:
        r = one(con, "SELECT id FROM employees WHERE employee_no = ?", (p["no"],))
        outlet_id = (outlets or {}).get(p.get("outlet"), home_outlet_id)   # optional per-person outlet code
        vals = (p["name"], outlet_id, unit_id[p["unit"]], p["position"], p.get("title"))
        if r:
            con.execute("""UPDATE employees SET full_name = ?, outlet_id = ?, department_id = ?, position_code = ?,
                           job_title = ?, status = 'ACTIVE' WHERE id = ?""", vals + (r["id"],))
            emp[p["key"]] = r["id"]
        else:
            emp[p["key"]] = con.execute("""INSERT INTO employees(full_name, outlet_id, department_id, position_code,
                                           job_title, employee_no) VALUES (?,?,?,?,?,?)""", vals + (p["no"],)).lastrowid
        u = one(con, "SELECT id FROM users WHERE employee_id = ?", (emp[p["key"]],))
        if u:
            con.execute("UPDATE users SET role = ? WHERE id = ?", (p["role"], u["id"]))
        else:   # permission level only for new users: changes made later in the Admin Portal win
            uid = con.execute("INSERT INTO users(employee_id, role, perm_level) VALUES (?,?,?)",
                              (emp[p["key"]], p["role"], p.get("level") or "EMPLOYEE")).lastrowid
            for cap in p.get("grant", []):
                con.execute("INSERT OR REPLACE INTO user_capabilities(user_id, capability, allowed) VALUES (?,?,1)",
                            (uid, cap))
    for p in data["people"]:
        con.execute("UPDATE employees SET manager_id = ? WHERE id = ?", (emp.get(p["reports_to"]), emp[p["key"]]))
    # people who came from the chart (employee no. OMI...) but are no longer in it become inactive
    keep = [p["no"] for p in data["people"]]
    con.execute("UPDATE employees SET status = 'INACTIVE' WHERE employee_no LIKE 'OMI%%' AND employee_no NOT IN (%s)"
                % ",".join("?" * len(keep)), keep)
    for u in data["units"]:
        con.execute("UPDATE departments SET head_employee_id = ? WHERE id = ?", (emp.get(u["head"]), unit_id[u["code"]]))

    con.execute("DELETE FROM org_assignments")
    con.execute("DELETE FROM org_functions")
    for seq, f in enumerate(data["functions"]):
        fid = con.execute("INSERT INTO org_functions(unit_id, code, seq) VALUES (?,?,?)",
                          (unit_id[f["unit"]], f["code"], seq)).lastrowid
        for key, slot in SLOTS.items():
            for i, who in enumerate(f.get(key, [])):
                if isinstance(who, dict):
                    con.execute("INSERT INTO org_assignments(function_id, slot, seq, position_code) VALUES (?,?,?,?)",
                                (fid, slot, i, who["position"]))
                else:
                    con.execute("INSERT INTO org_assignments(function_id, slot, seq, employee_id) VALUES (?,?,?,?)",
                                (fid, slot, i, emp[who]))
    derived = [emp[p["key"]] for p in data["people"] if p.get("derived")]
    for k, v in (("as_of", data.get("as_of")), ("source", data.get("source")), ("derived_lines", json.dumps(derived))):
        con.execute("INSERT OR REPLACE INTO org_meta(key, value) VALUES (?,?)", (k, v))
    return emp


# ---------------------------------------------------------------- structure helpers (used by other modules)
def unit_and_below(con, unit_id):
    out, frontier = {unit_id}, [unit_id]
    while frontier:
        q = ",".join("?" * len(frontier))
        kids = [r["id"] for r in rows(con, "SELECT id FROM departments WHERE parent_id IN (%s)" % q, frontier)]
        kids = [k for k in kids if k not in out]
        out.update(kids)
        frontier = kids
    return out


def direct_reports(con, emp_id):
    return {r["id"] for r in rows(con, "SELECT id FROM employees WHERE manager_id = ? AND status = 'ACTIVE'", (emp_id,))}


def downline(con, emp_id):
    out, frontier = set(), [emp_id]
    while frontier:
        q = ",".join("?" * len(frontier))
        kids = [r["id"] for r in rows(con, "SELECT id FROM employees WHERE manager_id IN (%s)" % q, frontier)]
        kids = [k for k in kids if k not in out and k != emp_id]
        out.update(kids)
        frontier = kids
    return out


def chain(con, emp_id):
    """Reporting line upwards: [{id, full_name, position_code}, ...] nearest manager first."""
    out, seen = [], {emp_id}
    cur = one(con, "SELECT manager_id FROM employees WHERE id = ?", (emp_id,))
    while cur and cur["manager_id"] and cur["manager_id"] not in seen:
        m = one(con, "SELECT id, full_name, position_code, manager_id FROM employees WHERE id = ?", (cur["manager_id"],))
        if not m:
            break
        seen.add(m["id"])
        out.append({k: m[k] for k in ("id", "full_name", "position_code")})
        cur = m
    return out


def employees_in_units(con, unit_ids):
    ids = sorted(unit_ids)
    if not ids:
        return set()
    return {r["id"] for r in rows(con, "SELECT id FROM employees WHERE department_id IN (%s)" % ",".join("?" * len(ids)), ids)}


def responsibilities(con, emp_id):
    return rows(con, """SELECT d.code AS unit_code, f.code AS function_code, a.slot
                        FROM org_assignments a JOIN org_functions f ON f.id = a.function_id
                        JOIN departments d ON d.id = f.unit_id WHERE a.employee_id = ?
                        ORDER BY CASE a.slot WHEN 'IN_CHARGE' THEN 0 WHEN 'SECOND' THEN 1 ELSE 2 END, f.seq""", (emp_id,))


def heads_of(con, emp_id):
    return [r["code"] for r in rows(con, "SELECT code FROM departments WHERE head_employee_id = ? ORDER BY seq", (emp_id,))]


def meta(con):
    m = {r["key"]: r["value"] for r in rows(con, "SELECT key, value FROM org_meta")}
    m["derived_lines"] = json.loads(m.get("derived_lines") or "[]")
    return m


# ---------------------------------------------------------------- read models for the UI / API
def chart(con):
    units = rows(con, """SELECT d.id, d.code, d.kind, d.parent_id, d.tone, d.head_employee_id, e.full_name AS head_name,
                                e.job_title AS head_title
                         FROM departments d LEFT JOIN employees e ON e.id = d.head_employee_id
                         WHERE d.active = 1 ORDER BY d.seq, d.code""")
    counts = {r["department_id"]: r["n"] for r in rows(
        con, "SELECT department_id, COUNT(*) AS n FROM employees WHERE status = 'ACTIVE' GROUP BY department_id")}
    fns = rows(con, "SELECT id, unit_id, code FROM org_functions ORDER BY seq")
    asg = rows(con, """SELECT a.function_id, a.slot, a.employee_id, a.position_code, e.full_name
                       FROM org_assignments a LEFT JOIN employees e ON e.id = a.employee_id ORDER BY a.seq""")
    by_fn = {}
    for a in asg:
        by_fn.setdefault(a["function_id"], {}).setdefault(a["slot"], []).append(
            {"employee_id": a["employee_id"], "name": a["full_name"], "position_code": a["position_code"]})
    for u in units:
        u["members"] = counts.get(u["id"], 0)
        u["functions"] = [{"code": f["code"], "slots": by_fn.get(f["id"], {})} for f in fns if f["unit_id"] == u["id"]]
    outlets = rows(con, """SELECT o.id, o.name, o.country_code, o.is_hq, COUNT(e.id) AS headcount
                           FROM outlets o LEFT JOIN employees e ON e.outlet_id = o.id AND e.status = 'ACTIVE'
                           WHERE o.active = 1 GROUP BY o.id ORDER BY o.is_hq DESC, o.name""")
    for o in outlets:
        o["oic"] = one(con, """SELECT id, full_name FROM employees WHERE outlet_id = ? AND position_code = 'OIC'
                               AND status = 'ACTIVE' ORDER BY id LIMIT 1""", (o["id"],))
    people = rows(con, """SELECT e.id, e.full_name, e.position_code, e.job_title, e.manager_id, e.department_id, d.code AS department_code,
                          o.name AS outlet_name, m.full_name AS manager_name
                          FROM employees e JOIN departments d ON d.id = e.department_id JOIN outlets o ON o.id = e.outlet_id
                          LEFT JOIN employees m ON m.id = e.manager_id WHERE e.status = 'ACTIVE' ORDER BY e.full_name""")
    nrep = {r["manager_id"]: r["n"] for r in rows(
        con, "SELECT manager_id, COUNT(*) AS n FROM employees WHERE status = 'ACTIVE' AND manager_id IS NOT NULL GROUP BY manager_id")}
    nresp = {r["employee_id"]: r["n"] for r in rows(
        con, "SELECT employee_id, COUNT(*) AS n FROM org_assignments WHERE employee_id IS NOT NULL GROUP BY employee_id")}
    for p in people:
        p["reports"] = nrep.get(p["id"], 0)
        p["responsibilities"] = nresp.get(p["id"], 0)
    total = len(fns)
    has = lambda slot: sum(1 for f in fns if by_fn.get(f["id"], {}).get(slot))
    coverage = {"functions": total, "in_charge": has("IN_CHARGE"), "second": has("SECOND"), "successor": has("SUCCESSOR"),
                "single_point": sum(1 for f in fns if by_fn.get(f["id"], {}).get("IN_CHARGE") and not by_fn[f["id"]].get("SECOND"))}
    return {"meta": meta(con), "units": units, "outlets": outlets, "people": people, "coverage": coverage}


def person(con, emp_id):
    e = one(con, """SELECT e.id, e.full_name, e.position_code, e.job_title, e.department_id, d.code AS department_code,
                    o.name AS outlet_name FROM employees e JOIN departments d ON d.id = e.department_id
                    JOIN outlets o ON o.id = e.outlet_id WHERE e.id = ?""", (emp_id,))
    if not e:
        return None
    path, cur = [], one(con, "SELECT id, code, parent_id FROM departments WHERE id = ?", (e["department_id"],))
    while cur:
        path.insert(0, cur["code"])
        cur = one(con, "SELECT id, code, parent_id FROM departments WHERE id = ?", (cur["parent_id"],)) if cur["parent_id"] else None
    e["unit_path"] = path
    e["chain"] = chain(con, emp_id)
    e["direct_reports"] = rows(con, """SELECT id, full_name, position_code FROM employees
                                       WHERE manager_id = ? AND status = 'ACTIVE' ORDER BY full_name""", (emp_id,))
    e["downline"] = len(downline(con, emp_id))
    e["responsibilities"] = responsibilities(con, emp_id)
    e["heads"] = heads_of(con, emp_id)
    e["derived_line"] = emp_id in meta(con)["derived_lines"]
    return e


if __name__ == "__main__":   # re-import the chart into an existing database
    import argparse
    import db
    ap = argparse.ArgumentParser()
    ap.add_argument("--db", default=os.path.join(ROOT, "data", "omi.db"))
    ap.add_argument("--file", default=CHART_FILE)
    ap.add_argument("--sync", action="store_true", help="refresh org/org_chart.json from the master first")
    a = ap.parse_args()
    if a.sync:
        r = sync_copy()
        print({None: "master not found at " + MASTER_FILE + "; using the copy",
               False: "copy already matches the master", True: "copy refreshed from the master"}[r])
    c = db.connect(a.db)
    db.init_schema(c)
    hq = one(c, "SELECT id FROM outlets WHERE is_hq = 1 ORDER BY id LIMIT 1")
    if not hq:
        raise SystemExit("No HQ outlet in " + a.db + ": start the app once to create the database, then re-import.")
    outlets = {r["code"]: r["id"] for r in rows(c, "SELECT id, code FROM outlets")}
    keys = import_chart(c, load_file(a.file), hq["id"], outlets)
    c.commit()
    print("imported", len(keys), "people")
