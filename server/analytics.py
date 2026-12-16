"""Dashboard queries. All dashboards read OFFICIAL results (latest Manager assessment per
employee per cycle — see v_official_results) and are filtered by the viewer's scope."""
from collections import defaultdict, OrderedDict

import scoring
from access import scope_sql
from db import now, rows

BOXES = ["CORE_TALENT", "POTENTIAL_STOCK", "SEEDLING", "MAIN_FORCE", "RELIABLE_MEMBER", "LEARNER",
         "HIGH_RISK_TALENT", "CLOCK_IN_GROUP", "MISMATCH_TALENT"]
ALL_CULTURE = [d for d, _ in scoring.CULTURE_DIMENSIONS]
LEVEL_RANK = {"HIGH": 3, "MEDIUM": 2, "LOW": 1}

GROUP_COLUMNS = {
    "outlet": ("f.outlet_id", "o.name"),
    "department": ("f.department_code", "f.department_code"),
    "country": ("f.country_code", "f.country_code"),
}


def _official(con, scope, cycle_id, extra_select="", extra_join=""):
    where, params = scope_sql(scope, "f.employee_id")
    return rows(con, """
        SELECT f.*, o.name AS outlet_name, e.full_name %s
        FROM v_official_results f
        JOIN outlets o ON o.id = f.outlet_id
        JOIN employees e ON e.id = f.employee_id %s
        WHERE f.cycle_id = ? AND %s""" % (extra_select, extra_join, where), [cycle_id] + params)


def _group_key(r, by):
    if by == "outlet":
        return str(r["outlet_id"]), r["outlet_name"]
    if by == "department":
        return r["department_code"], r["department_code"]
    return r["country_code"], r["country_code"]


# ---------------------------------------------------------------- 1. talent distribution
def distribution(con, scope, cycle_id, by="outlet"):
    data = _official(con, scope, cycle_id)
    groups = OrderedDict()
    total = {b: 0 for b in BOXES}
    for r in sorted(data, key=lambda r: _group_key(r, by)[1]):
        key, label = _group_key(r, by)
        g = groups.setdefault(key, {"key": key, "label": label, "counts": {b: 0 for b in BOXES}, "n": 0})
        if r["box_code"]:
            g["counts"][r["box_code"]] += 1
            total[r["box_code"]] += 1
        g["n"] += 1
    return {"by": by, "boxes": BOXES, "groups": list(groups.values()),
            "total": {"counts": total, "n": len(data)}}


# ---------------------------------------------------------------- 2. culture heat map
def culture_heatmap(con, scope, cycle_id, by="outlet"):
    data = _official(con, scope, cycle_id)
    ids = [r["assessment_id"] for r in data]
    scores = defaultdict(dict)
    for i in range(0, len(ids), 500):
        chunk = ids[i:i + 500]
        for c in rows(con, "SELECT assessment_id, dimension, score FROM culture_scores WHERE assessment_id IN (%s)"
                      % ",".join("?" * len(chunk)), chunk):
            scores[c["assessment_id"]][c["dimension"]] = c["score"]
    groups = OrderedDict()
    org = defaultdict(list)
    for r in sorted(data, key=lambda r: _group_key(r, by)[1]):
        key, label = _group_key(r, by)
        g = groups.setdefault(key, {"key": key, "label": label, "vals": defaultdict(list), "n": 0})
        g["n"] += 1
        for d in ALL_CULTURE:
            v = scores[r["assessment_id"]].get(d)
            if v is not None:
                g["vals"][d].append(v)
                org[d].append(v)
    def avg(vs):
        return round(sum(vs) / len(vs), 2) if vs else None
    out = [{"key": g["key"], "label": g["label"], "n": g["n"],
            "scores": {d: avg(g["vals"][d]) for d in ALL_CULTURE}} for g in groups.values()]
    return {"by": by, "dimensions": scoring.HEATMAP_DIMENSIONS, "all_dimensions": ALL_CULTURE,
            "groups": out, "org": {"n": len(data), "scores": {d: avg(org[d]) for d in ALL_CULTURE}}}


# ---------------------------------------------------------------- 3. talent pipeline
import questionnaire as _qn
PIPELINE_ROLES = _qn.PIPELINE_ROLES
READINESS = _qn.READINESS


def pipeline(con, scope, cycle_id):
    where, params = scope_sql(scope, "p.employee_id")
    items = rows(con, """
        SELECT p.*, e.full_name, e.position_code, o.name AS outlet_name, d.code AS department_code,
               s.full_name AS successor_for_name, f.box_code, f.mindset, f.passion, f.ability
        FROM talent_pipeline p
        JOIN employees e ON e.id = p.employee_id
        JOIN outlets o ON o.id = e.outlet_id
        JOIN departments d ON d.id = e.department_id
        LEFT JOIN employees s ON s.id = p.successor_for_id
        LEFT JOIN v_official_results f ON f.employee_id = p.employee_id AND f.cycle_id = p.cycle_id
        WHERE p.cycle_id = ? AND %s
        ORDER BY p.target_role, p.readiness, e.full_name""" % where, [cycle_id] + params)
    matrix = {role: {rd: 0 for rd in READINESS} for role in PIPELINE_ROLES}
    names = {role: {rd: [] for rd in READINESS} for role in PIPELINE_ROLES}
    for it in items:
        matrix[it["target_role"]][it["readiness"]] += 1
        names[it["target_role"]][it["readiness"]].append({"id": it["employee_id"], "name": it["full_name"]})
    return {"roles": PIPELINE_ROLES, "readiness": READINESS, "matrix": matrix, "names": names, "items": items}


# ---------------------------------------------------------------- 4. high risk
def high_risk(con, scope, cycle_id):
    data = _official(con, scope, cycle_id, extra_select=", tr.level AS turnover_risk",
                     extra_join="LEFT JOIN turnover_risk tr ON tr.employee_id = f.employee_id AND tr.cycle_id = f.cycle_id")
    where, params = scope_sql(scope, "tr.employee_id")
    # turnover risk can be flagged for someone without an official assessment this cycle
    seen = {r["employee_id"] for r in data}
    extra = rows(con, """
        SELECT tr.employee_id, tr.level AS turnover_risk, e.full_name, e.position_code, o.name AS outlet_name,
               d.code AS department_code
        FROM turnover_risk tr JOIN employees e ON e.id = tr.employee_id
        JOIN outlets o ON o.id = e.outlet_id JOIN departments d ON d.id = e.department_id
        WHERE tr.cycle_id = ? AND %s""" % where, [cycle_id] + params)
    people = []
    for r in data:
        flags = []
        if r["mindset_level"] == "LOW" and r["ability_level"] == "HIGH":
            flags.append("LOW_MINDSET_HIGH_ABILITY")
        if r["turnover_risk"] == "HIGH":
            flags.append("HIGH_TURNOVER")
        if r["culture_risk"]:
            flags.append("SEVERE_CULTURE_RISK" if r["severe_culture_risk"] else "CULTURE_RISK")
        rs = scoring.role_standard(r["position_code"], r["mindset"], r["passion"])
        if rs and rs["meets"] is False:
            flags.append("BELOW_ROLE_STANDARD")
        if flags:
            people.append({k: r[k] for k in ("employee_id", "full_name", "position_code", "outlet_name",
                                              "department_code", "box_code", "mindset", "passion", "ability",
                                              "turnover_risk")} | {"flags": flags, "role_standard": rs})
    for r in extra:
        if r["employee_id"] not in seen and r["turnover_risk"] == "HIGH":
            people.append(dict(r, box_code=None, mindset=None, passion=None, ability=None, flags=["HIGH_TURNOVER"]))
    summary = {k: sum(1 for p in people if any(f.startswith(k) or f == k for f in p["flags"]))
               for k in ("LOW_MINDSET_HIGH_ABILITY", "HIGH_TURNOVER")}
    summary["CULTURE_RISK"] = sum(1 for p in people if any("CULTURE_RISK" in f for f in p["flags"]))
    summary["SEVERE_CULTURE_RISK"] = sum(1 for p in people if "SEVERE_CULTURE_RISK" in p["flags"])
    summary["BELOW_ROLE_STANDARD"] = sum(1 for p in people if "BELOW_ROLE_STANDARD" in p["flags"])
    order = {"SEVERE_CULTURE_RISK": 0, "LOW_MINDSET_HIGH_ABILITY": 1, "BELOW_ROLE_STANDARD": 2, "HIGH_TURNOVER": 3,
             "CULTURE_RISK": 4}
    people.sort(key=lambda p: (min(order[f] for f in p["flags"]), -len(p["flags"]), p["full_name"]))
    return {"assessed": len(data), "summary": summary, "people": people}


# ---------------------------------------------------------------- 5. trends
def _bucket(year, period, grain):
    if grain == "Y":
        return str(year)
    if grain == "H":
        half = period if period.startswith("H") else ("H1" if period in ("Q1", "Q2") else "H2")
        return "%d %s" % (year, half)
    return "%d %s" % (year, period) if period.startswith("Q") else None


def _box_rank(box):
    for (y, x), b in scoring.NINE_BOX.items():
        if b == box:
            return LEVEL_RANK[y] + LEVEL_RANK[x]
    return None


def trends(con, scope, grain="Q", employee_id=None, released_only=False):
    where, params = scope_sql(scope, "f.employee_id")
    if released_only:
        where += " AND c.results_released = 1"
    if employee_id:
        where += " AND f.employee_id = ?"
        params = params + [employee_id]
    data = rows(con, """SELECT f.*, c.start_date FROM v_official_results f
                        JOIN review_cycles c ON c.id = f.cycle_id
                        WHERE %s ORDER BY c.start_date, f.assessment_id""" % where, params)
    culture = defaultdict(dict)
    ids = [r["assessment_id"] for r in data]
    for i in range(0, len(ids), 500):
        chunk = ids[i:i + 500]
        for c in rows(con, "SELECT assessment_id, dimension, score FROM culture_scores WHERE assessment_id IN (%s)"
                      % ",".join("?" * len(chunk)), chunk):
            culture[c["assessment_id"]][c["dimension"]] = c["score"]
    # bucket -> employee -> list of rows (chronological)
    buckets = OrderedDict()
    for r in data:
        b = _bucket(r["year"], r["period"], grain)
        if b is None:
            continue
        buckets.setdefault(b, defaultdict(list))[r["employee_id"]].append(r)
    keys = sorted(buckets.keys())

    def avg(vs):
        vs = [v for v in vs if v is not None]
        return round(sum(vs) / len(vs), 2) if vs else None

    series, prev_box = [], {}
    for b in keys:
        per_emp = buckets[b]
        emp_scores = {k: [] for k in ("mindset", "passion", "ability")}
        emp_culture = defaultdict(list)
        boxes = {bx: 0 for bx in BOXES}
        latest_box = {}
        for emp, rs in per_emp.items():
            for k in emp_scores:
                emp_scores[k].append(avg([r[k] for r in rs]))
            for d in ALL_CULTURE:
                emp_culture[d].append(avg([culture[r["assessment_id"]].get(d) for r in rs]))
            box = rs[-1]["box_code"]
            latest_box[emp] = box
            if box:
                boxes[box] += 1
        moves = {"UP": 0, "SAME": 0, "DOWN": 0}
        transitions = defaultdict(int)
        for emp, box in latest_box.items():
            if emp in prev_box and prev_box[emp] and box:
                a, z = _box_rank(prev_box[emp]), _box_rank(box)
                moves["UP" if z > a else "DOWN" if z < a else "SAME"] += 1
                if prev_box[emp] != box:
                    transitions[(prev_box[emp], box)] += 1
        prev_box.update(latest_box)
        series.append({
            "bucket": b, "n": len(per_emp),
            "mindset": avg(emp_scores["mindset"]), "passion": avg(emp_scores["passion"]),
            "ability": avg(emp_scores["ability"]),
            "culture": {d: avg(emp_culture[d]) for d in ALL_CULTURE},
            "boxes": boxes, "movement": moves,
            "transitions": sorted([{"from": f, "to": t, "n": n} for (f, t), n in transitions.items()],
                                  key=lambda x: -x["n"])[:8],
        })
    return {"grain": grain, "boxes": BOXES, "dimensions": scoring.HEATMAP_DIMENSIONS,
            "all_dimensions": ALL_CULTURE, "series": series}


# ---------------------------------------------------------------- aggregation snapshot (BI / AI)
def refresh_aggregations(con, cycle_id):
    data = rows(con, "SELECT * FROM v_official_results WHERE cycle_id = ?", (cycle_id,))
    cult = defaultdict(dict)
    for c in rows(con, """SELECT cs.assessment_id, cs.dimension, cs.score FROM culture_scores cs
                          JOIN v_official_results f ON f.assessment_id = cs.assessment_id
                          WHERE f.cycle_id = ?""", (cycle_id,)):
        cult[c["assessment_id"]][c["dimension"]] = c["score"]
    groups = defaultdict(list)
    for r in data:
        groups[("ORG", "ALL")].append(r)
        groups[("OUTLET", r["outlet_code"])].append(r)
        groups[("DEPARTMENT", r["department_code"])].append(r)
        groups[("COUNTRY", r["country_code"])].append(r)
    ts = now()
    out = []
    for (gt, gk), rs in groups.items():
        def avg(vs):
            vs = [v for v in vs if v is not None]
            return round(sum(vs) / len(vs), 3) if vs else None
        out.append((gt, gk, "HEADCOUNT_ASSESSED", len(rs)))
        for k in ("mindset", "passion", "ability"):
            out.append((gt, gk, "AVG_" + k.upper(), avg([r[k] for r in rs])))
        for b in BOXES:
            out.append((gt, gk, "COUNT_BOX_" + b, sum(1 for r in rs if r["box_code"] == b)))
        for d in ALL_CULTURE:
            out.append((gt, gk, "AVG_CULTURE_" + d, avg([cult[r["assessment_id"]].get(d) for r in rs])))
        out.append((gt, gk, "COUNT_CULTURE_RISK", sum(r["culture_risk"] for r in rs)))
    con.execute("DELETE FROM dashboard_aggregations WHERE cycle_id = ?", (cycle_id,))
    con.executemany("""INSERT INTO dashboard_aggregations(cycle_id, group_type, group_key, metric, value, computed_at)
                       VALUES (?,?,?,?,?,?)""", [(cycle_id, gt, gk, m, v, ts) for gt, gk, m, v in out])
