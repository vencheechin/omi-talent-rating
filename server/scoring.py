"""OMI scoring engine — culture scores, talent scores, thresholds and Nine Box.

The formulas in CULTURE_DIMENSIONS, TALENT_DIMENSIONS, THRESHOLDS and the Core Talent
rule are the finalised OMI model: DO NOT MODIFY.

Items marked `# CONFIRM` are details the specification does not state. They live in
one place so HQ can confirm or change them without touching the engine.

Pure functions, no database access: the same engine scores live previews, submitted
assessments and any future batch / AI re-scoring.
"""

# ---------------------------------------------------------------- culture (DO NOT MODIFY)
CULTURE_DIMENSIONS = [
    ("ALTRUISM", ["M1"]),
    ("GRATITUDE", ["M2"]),
    ("GROWTH_MINDSET", ["M3"]),
    ("NVC", ["M4", "M5"]),
    ("LONG_TERM_THINKING", ["M6"]),
    ("CULTURE_INFLUENCE", ["M6"]),          # "Culture Propagation"
    ("OWNERSHIP", ["P1", "P2", "P3", "P4"]),
    ("VALUE_CREATION", ["P5", "P6", "A7"]),
    ("TALENT_DEVELOPMENT", ["A9"]),
]
# The six culture dimensions shown on the Culture Heat Map
HEATMAP_DIMENSIONS = ["ALTRUISM", "GRATITUDE", "GROWTH_MINDSET", "NVC",
                      "LONG_TERM_THINKING", "CULTURE_INFLUENCE"]

# ---------------------------------------------------------------- talent (DO NOT MODIFY)
TALENT_DIMENSIONS = {
    "mindset": ["M1", "M2", "M3", "M4", "M5", "M6"],
    "passion": ["P1", "P2", "P3", "P4", "P5", "P6"],
    "ability": ["A1", "A2", "A3", "A4", "A5", "A6", "A7", "A8", "A9"],
}
# (Leadership / Area Manager averages moved to Section 2.0 Role Effectiveness: see role_effectiveness())

# ---------------------------------------------------------------- thresholds (DO NOT MODIFY)
HIGH_MIN = 4.20     # High   4.20 - 5.00
MEDIUM_MIN = 3.20   # Medium 3.20 - 4.19 ; Low below 3.20

# ---------------------------------------------------------------- Core Talent rule (DO NOT MODIFY)
CORE_MIN_MINDSET = 4.2
CORE_MIN_PASSION = 4.2
CORE_MIN_ABILITY = 4.2
CORE_MIN_A9 = 4.0

# ---------------------------------------------------------------- Nine Box grid
# Rows = Mindset level, columns = Ability level, in the order the OMI model lists the boxes.
NINE_BOX = {
    ("HIGH", "HIGH"): "CORE_TALENT",
    ("HIGH", "MEDIUM"): "POTENTIAL_STOCK",
    ("HIGH", "LOW"): "SEEDLING",
    ("MEDIUM", "HIGH"): "MAIN_FORCE",
    ("MEDIUM", "MEDIUM"): "RELIABLE_MEMBER",
    ("MEDIUM", "LOW"): "LEARNER",
    ("LOW", "HIGH"): "HIGH_RISK_TALENT",
    ("LOW", "MEDIUM"): "CLOCK_IN_GROUP",
    ("LOW", "LOW"): "MISMATCH_TALENT",
}
NINE_BOX_Y_AXIS = "mindset"   # CONFIRM: vertical axis of the grid
NINE_BOX_X_AXIS = "ability"   # CONFIRM: horizontal axis of the grid
# CONFIRM: box used when the grid says Core Talent but the Core Talent rule fails
CORE_FALLBACK_BOX = "POTENTIAL_STOCK"

# ---------------------------------------------------------------- culture risk
# CONFIRM: a Mindset item (M1-M6) rated at or below this is a SEVERE culture risk
SEVERE_RISK_MAX_ITEM_RATING = 1
# CONFIRM: culture risk (non-severe) if any heat-map culture dimension is below this,
# or any Mindset item is rated at or below CULTURE_RISK_MAX_ITEM_RATING
CULTURE_RISK_DIMENSION_BELOW = MEDIUM_MIN
CULTURE_RISK_MAX_ITEM_RATING = 2


def _avg(values):
    vals = [v for v in values if v is not None]
    if not vals:
        return None
    return round(sum(vals) / len(vals), 2)


def level(score):
    if score is None:
        return None
    s = round(score, 2)
    if s >= HIGH_MIN:
        return "HIGH"
    if s >= MEDIUM_MIN:
        return "MEDIUM"
    return "LOW"


def culture_scores(ratings):
    """ratings: dict question_code -> int 1..5 or None (N/O / not shown).
    Returns {dimension: {'score': float|None, 'items_rated': int}}."""
    out = {}
    for dim, items in CULTURE_DIMENSIONS:
        vals = [ratings.get(q) for q in items]
        out[dim] = {"score": _avg(vals), "items_rated": sum(v is not None for v in vals)}
    return out


def talent_scores(ratings):
    out = {k: _avg([ratings.get(q) for q in items]) for k, items in TALENT_DIMENSIONS.items()}
    out["a9"] = ratings.get("A9")
    for k in ("mindset", "passion", "ability"):
        out[k + "_level"] = level(out[k])
    return out


def culture_risk(ratings, culture):
    reasons, severe = [], False
    for q in TALENT_DIMENSIONS["mindset"]:
        v = ratings.get(q)
        if v is not None and v <= SEVERE_RISK_MAX_ITEM_RATING:
            severe = True
            reasons.append("SEVERE_ITEM_" + q)
        elif v is not None and v <= CULTURE_RISK_MAX_ITEM_RATING:
            reasons.append("LOW_ITEM_" + q)
    for dim in HEATMAP_DIMENSIONS:
        s = culture[dim]["score"]
        if s is not None and s < CULTURE_RISK_DIMENSION_BELOW:
            reasons.append("LOW_DIM_" + dim)
    return {"culture_risk": bool(reasons), "severe": severe, "reasons": reasons}


def core_gate(talent, risk):
    """Core Talent rule. Returns list of failure reason codes (empty = passed)."""
    fails = []
    def below(v, m):
        return v is None or round(v, 2) < m
    if below(talent["mindset"], CORE_MIN_MINDSET):
        fails.append("MINDSET")
    if below(talent["passion"], CORE_MIN_PASSION):
        fails.append("PASSION")
    if below(talent["ability"], CORE_MIN_ABILITY):
        fails.append("ABILITY")
    if below(talent["a9"], CORE_MIN_A9):
        fails.append("A9")
    if risk["severe"]:
        fails.append("SEVERE_CULTURE_RISK")
    return fails


def nine_box(talent, risk):
    y = talent[NINE_BOX_Y_AXIS + "_level"]
    x = talent[NINE_BOX_X_AXIS + "_level"]
    fails = core_gate(talent, risk)
    if y is None or x is None:
        return {"box": None, "core_gate_passed": False, "core_gate_fail_reasons": fails}
    box = NINE_BOX[(y, x)]
    if box == "CORE_TALENT" and fails:
        box = CORE_FALLBACK_BOX
    return {"box": box, "core_gate_passed": not fails, "core_gate_fail_reasons": fails}


def role_effectiveness(ratings, role_set):
    """Section 2.0: average of the role-set questions (N/O excluded) and its High/Medium/Low level.
    Kept apart from talent: never used by Mindset, Passion, Ability, Nine Box or the Core gate."""
    import questionnaire as qn
    if not role_set:
        return None
    qs = qn.QUESTIONS[qn.role_section(role_set)]
    vals = [ratings.get(q) for q in qs]
    score = _avg(vals)
    return {"role_set": role_set, "score": score, "level": level(score), "items_rated": sum(v is not None for v in vals)}


def role_standard(position_code, mindset, passion):
    """Minimum Mindset and Passion for the position (questionnaire.ROLE_STANDARD_*). A dimension with no
    score (all N/O) is reported as unknown (None), not as a failure."""
    import questionnaire as qn
    group = qn.ROLE_STANDARD_GROUP.get(position_code)
    if not group:
        return None
    minimum = qn.ROLE_STANDARD_MIN[group]
    ok = lambda v: None if v is None else v >= minimum
    m_ok, p_ok = ok(mindset), ok(passion)
    return {"group": group, "min": minimum, "mindset_ok": m_ok, "passion_ok": p_ok,
            "meets": None if m_ok is None and p_ok is None else (m_ok is not False and p_ok is not False)}


def score_assessment(ratings):
    """Full scoring of one assessment. ratings: {question_code: int|None}."""
    culture = culture_scores(ratings)
    talent = talent_scores(ratings)
    risk = culture_risk(ratings, culture)
    box = nine_box(talent, risk)
    return {"culture": culture, "talent": talent, "risk": risk, "nine_box": box}
