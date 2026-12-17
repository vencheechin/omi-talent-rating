"""360-degree comparison: Self vs Manager vs Peer vs Subordinate.

This is an analysis layer on top of the finalised OMI scoring. It never changes an
assessment's own scores or Nine Box. Rules marked CONFIRM are analysis settings HQ can tune.
"""
from math import sqrt

GROUPS = ["SELF", "MANAGER", "PEER", "DIRECT_REPORT"]
OTHER_GROUPS = ["MANAGER", "PEER", "DIRECT_REPORT"]

# CONFIRM: a gap of at least this many rating points between Self and Others is a finding
GAP_THRESHOLD = 1.0
# CONFIRM: "agreed" strength / development use the OMI High / Low thresholds
STRENGTH_MIN = 4.20
DEVELOPMENT_BELOW = 3.00   # = scoring.MEDIUM_MIN
# CONFIRM: alignment score bands (0-100)
ALIGNMENT_HIGH = 85
ALIGNMENT_MODERATE = 70
# CONFIRM: Others = equal weight per rater group (so five peers don't outweigh one manager)
OTHERS_EQUAL_GROUP_WEIGHT = True


def _mean(vals):
    vals = [v for v in vals if v is not None]
    return round(sum(vals) / len(vals), 2) if vals else None


def _sd(vals):
    vals = [v for v in vals if v is not None]
    if len(vals) < 2:
        return None
    m = sum(vals) / len(vals)
    return round(sqrt(sum((v - m) ** 2 for v in vals) / len(vals)), 2)


def compare(by_group):
    """by_group: {group: [value|None per rater]} for ONE item (question or dimension).

    Returns individual values, per-group average and spread, Others average,
    Self-vs-Others gap, between-group range, and a finding code."""
    groups = {}
    for g in GROUPS:
        vals = by_group.get(g, [])
        groups[g] = {"values": vals, "avg": _mean(vals), "n": sum(v is not None for v in vals), "sd": _sd(vals)}
    self_v = groups["SELF"]["avg"]
    if OTHERS_EQUAL_GROUP_WEIGHT:
        others = _mean([groups[g]["avg"] for g in OTHER_GROUPS])
    else:
        others = _mean([v for g in OTHER_GROUPS for v in groups[g]["values"]])
    present = [groups[g]["avg"] for g in GROUPS if groups[g]["avg"] is not None]
    gap = round(self_v - others, 2) if self_v is not None and others is not None else None
    return {
        "groups": groups,
        "others": others,
        "gap": gap,                                   # + = sees self higher than others do
        "range": round(max(present) - min(present), 2) if len(present) >= 2 else None,
        "finding": finding(self_v, others),
    }


def finding(self_v, others):
    """Johari-style classification of one item."""
    if self_v is None or others is None:
        return None
    if self_v - others >= GAP_THRESHOLD:
        return "BLIND_SPOT"          # rates self clearly higher than others do
    if others - self_v >= GAP_THRESHOLD:
        return "HIDDEN_STRENGTH"     # others rate clearly higher than self
    if self_v >= STRENGTH_MIN and others >= STRENGTH_MIN:
        return "AGREED_STRENGTH"
    if self_v < DEVELOPMENT_BELOW and others < DEVELOPMENT_BELOW:
        return "AGREED_DEVELOPMENT"
    return None


def alignment(items):
    """0-100: how closely the self view matches others, over every item both rated.
    100 = identical; each full rating point of average absolute gap costs 25 points."""
    gaps = [abs(i["gap"]) for i in items if i["gap"] is not None]
    if not gaps:
        return {"score": None, "band": None, "items": 0, "mean_abs_gap": None}
    mag = sum(gaps) / len(gaps)
    score = max(0, round(100 * (1 - mag / 4)))
    band = "HIGH" if score >= ALIGNMENT_HIGH else "MODERATE" if score >= ALIGNMENT_MODERATE else "LOW"
    return {"score": score, "band": band, "items": len(gaps), "mean_abs_gap": round(mag, 2)}


# CONFIRM: pairwise alignment pairs (Amendment 4) and bands. Alignment % = 100 - 25 x mean absolute
# gap over every question both groups rated (a full 4-point gap = 0 %). High >= 85, Medium >= 70, else Low.
PAIRS = [("SELF", "MANAGER"), ("SELF", "PEER"), ("SELF", "DIRECT_REPORT"),
         ("MANAGER", "PEER"), ("MANAGER", "DIRECT_REPORT")]


def pairwise(questions):
    out = []
    for a, b in PAIRS:
        gaps = [abs(q["groups"][a]["avg"] - q["groups"][b]["avg"]) for q in questions
                if q["groups"][a]["avg"] is not None and q["groups"][b]["avg"] is not None]
        if not gaps:
            out.append({"a": a, "b": b, "score": None, "band": None, "items": 0, "mean_abs_gap": None})
            continue
        mag = sum(gaps) / len(gaps)
        score = max(0, round(100 * (1 - mag / 4)))
        band = "HIGH" if score >= ALIGNMENT_HIGH else "MODERATE" if score >= ALIGNMENT_MODERATE else "LOW"
        out.append({"a": a, "b": b, "score": score, "band": band, "items": len(gaps), "mean_abs_gap": round(mag, 2)})
    return out


def group_gaps(item):
    """Amendment 3: Self minus each other group. A gap >= GAP_THRESHOLD flags a Potential Blind Spot
    (sees self higher); <= -GAP_THRESHOLD a Hidden Strength (others see more)."""
    s = item["groups"]["SELF"]["avg"]
    gaps, blind, hidden = {}, [], []
    for g in OTHER_GROUPS:
        v = item["groups"][g]["avg"]
        if s is None or v is None:
            continue
        gaps[g] = round(s - v, 2)
        if gaps[g] >= GAP_THRESHOLD:
            blind.append(g)
        elif gaps[g] <= -GAP_THRESHOLD:
            hidden.append(g)
    return {"gaps": gaps, "blind_spot": blind, "hidden_strength": hidden}


# ---------------------------------------------------------------- report assembly (database)
TALENT_KEYS = ["mindset", "passion", "ability"]   # Section 1.0 only (2.0 role score is reported apart)


def build_report(con, employee_id, cycle_id, viewer_employee_id):
    """Everything the 360 view needs for one employee in one cycle."""
    import questionnaire as qn
    import scoring
    from db import rows

    cycles = rows(con, """
        SELECT c.id, c.year, c.period,
               SUM(a.reviewer_type = 'SELF') AS n_self, SUM(a.reviewer_type = 'MANAGER') AS n_manager,
               SUM(a.reviewer_type = 'PEER') AS n_peer, SUM(a.reviewer_type = 'DIRECT_REPORT') AS n_direct_report
        FROM assessments a JOIN review_cycles c ON c.id = a.cycle_id
        WHERE a.employee_id = ? AND a.status = 'SUBMITTED' AND a.superseded_by IS NULL
        GROUP BY c.id ORDER BY c.start_date DESC, c.id DESC""", (employee_id,))
    if not cycles:
        return {"cycles": [], "cycle_id": None}
    if not cycle_id or not any(c["id"] == cycle_id for c in cycles):
        # default: the latest cycle with a self review plus at least one other group
        full = [c for c in cycles if c["n_self"] and (c["n_manager"] or c["n_peer"] or c["n_direct_report"])]
        cycle_id = (full or cycles)[0]["id"]

    subject_view = viewer_employee_id == employee_id
    ax = rows(con, """
        SELECT a.id, a.reviewer_type, a.reviewer_employee_id, a.submitted_at, a.position_code,
               r.full_name AS reviewer_name, t.mindset, t.passion, t.ability, rs.score AS role_score,
               rs.role_set, n.box_code
        FROM assessments a JOIN employees r ON r.id = a.reviewer_employee_id
        LEFT JOIN talent_scores t ON t.assessment_id = a.id
        LEFT JOIN role_scores rs ON rs.assessment_id = a.id
        LEFT JOIN nine_box_results n ON n.assessment_id = a.id
        WHERE a.employee_id = ? AND a.cycle_id = ? AND a.status = 'SUBMITTED' AND a.superseded_by IS NULL
        ORDER BY CASE a.reviewer_type WHEN 'SELF' THEN 1 WHEN 'MANAGER' THEN 2 WHEN 'PEER' THEN 3 ELSE 4 END, a.id""",
              (employee_id, cycle_id))
    import settings
    anon_groups = settings.anonymous_groups(con)
    counters, raters = {}, []
    for a in ax:
        g = a["reviewer_type"]
        counters[g] = counters.get(g, 0) + 1
        anonymous = subject_view and g in anon_groups
        raters.append({
            "assessment_id": a["id"], "group": g, "index": counters[g],
            "name": None if anonymous else a["reviewer_name"],
            "reviewer_employee_id": None if anonymous else a["reviewer_employee_id"],
            "submitted_at": a["submitted_at"], "box_code": a["box_code"],
            "scores": {k: a[k] for k in TALENT_KEYS},
            "role_score": a["role_score"], "role_set": a["role_set"],
        })
    ids = [r["assessment_id"] for r in raters]
    group_of = {r["assessment_id"]: r["group"] for r in raters}
    marks = ",".join("?" * len(ids)) or "NULL"
    resp = rows(con, "SELECT assessment_id, question_code, rating_code, rating_value FROM responses "
                     "WHERE assessment_id IN (%s)" % marks, ids)
    cult = rows(con, "SELECT assessment_id, dimension, score FROM culture_scores WHERE assessment_id IN (%s)" % marks, ids)

    def grouped(values):   # values: {assessment_id: value}
        out = {g: [] for g in GROUPS}
        for aid in ids:
            if aid in values:
                out[group_of[aid]].append(values[aid])
        return out

    # questions
    by_q = {}
    for r in resp:
        by_q.setdefault(r["question_code"], {})[r["assessment_id"]] = r
    questions = []
    for sec, _seq, _rule in qn.SECTIONS:
        for q in qn.QUESTIONS[sec]:
            if q not in by_q:
                continue
            vals = {aid: r["rating_value"] for aid, r in by_q[q].items()}
            item = compare(grouped(vals))
            item.update({"code": q, "section": sec,
                         "ratings": {str(aid): r["rating_code"] for aid, r in by_q[q].items()}})
            questions.append(item)

    # talent + culture dimensions (from each rater's stored scores)
    talent = []
    for k in TALENT_KEYS:
        vals = {r["assessment_id"]: r["scores"][k] for r in raters if r["scores"][k] is not None}
        if vals:
            item = compare(grouped(vals))
            item["code"] = k
            item.update(group_gaps(item))
            talent.append(item)
    # Section 2.0 role effectiveness, per rater group (separate from talent)
    rvals = {r["assessment_id"]: r["role_score"] for r in raters if r.get("role_score") is not None}
    role = None
    if rvals:
        role = compare(grouped(rvals))
        role.update(group_gaps(role))
        role["role_set"] = next(r["role_set"] for r in raters if r.get("role_set"))
    org = rows(con, "SELECT AVG(mindset) AS mindset, AVG(passion) AS passion, AVG(ability) AS ability, COUNT(*) AS n "
                    "FROM v_official_results WHERE cycle_id = ?", (cycle_id,))[0]
    org_avg = {k: (round(org[k], 2) if org[k] is not None else None) for k in TALENT_KEYS}
    org_avg["n"] = org["n"]
    culture = []
    cmap = {}
    for c in cult:
        cmap.setdefault(c["dimension"], {})[c["assessment_id"]] = c["score"]
    for dim, _items in scoring.CULTURE_DIMENSIONS:
        if dim in cmap:
            item = compare(grouped(cmap[dim]))
            item["code"] = dim
            culture.append(item)

    def pick(f):
        sel = [q for q in questions if q["finding"] == f]
        return sorted(sel, key=lambda q: -abs(q["gap"] or 0))

    return {
        "cycles": cycles, "cycle_id": cycle_id, "subject_view": subject_view,
        "raters": raters,
        "group_counts": {g: counters.get(g, 0) for g in GROUPS},
        "questions": questions, "talent": talent, "culture": culture, "role": role, "org_avg": org_avg,
        "alignment": alignment(questions),
        "pairwise": pairwise(questions),
        "alignment_by_section": {s: alignment([q for q in questions if q["section"] == s])["score"]
                                 for s, _a, _b in qn.SECTIONS if any(q["section"] == s for q in questions)},
        "findings": {f: [q["code"] for q in pick(f)] for f in
                     ("BLIND_SPOT", "HIDDEN_STRENGTH", "AGREED_STRENGTH", "AGREED_DEVELOPMENT")},
        "settings": {"gap_threshold": GAP_THRESHOLD, "alignment_high": ALIGNMENT_HIGH,
                     "alignment_moderate": ALIGNMENT_MODERATE},
    }
