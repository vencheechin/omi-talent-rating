"""OMI scoring engine — culture scores, talent scores, thresholds and Nine Box.

The formulas in CULTURE_DIMENSIONS, TALENT_DIMENSIONS, THRESHOLDS and the Core Talent
rule are the finalised OMI model: DO NOT MODIFY.

Items marked `# CONFIRM` are details the specification does not state. They live in
one place so HQ can confirm or change them without touching the engine.

Pure functions, no database access: the same engine scores live previews, submitted
assessments and any future batch / AI re-scoring.
"""

# ---------------------------------------------------------------- culture (DO NOT MODIFY)
# V3.0 26-question model: six culture scores, two Mindset items each
CULTURE_DIMENSIONS = [
    ("ALTRUISM", ["M1", "M2"]),             # 利他
    ("GRATITUDE", ["M3", "M4"]),            # 感恩
    ("GROWTH_MINDSET", ["M5", "M6"]),       # 成长型思维
    ("NVC", ["M7", "M8"]),                  # 非暴力沟通
    ("LONG_TERM_THINKING", ["M9", "M10"]),  # 长期主义
    ("CULTURE_INFLUENCE", ["M11", "M12"]),  # 文化传播
]
# The six culture dimensions shown on the Culture Heat Map
HEATMAP_DIMENSIONS = ["ALTRUISM", "GRATITUDE", "GROWTH_MINDSET", "NVC",
                      "LONG_TERM_THINKING", "CULTURE_INFLUENCE"]

# ---------------------------------------------------------------- talent (DO NOT MODIFY)
TALENT_DIMENSIONS = {
    "mindset": ["M1", "M2", "M3", "M4", "M5", "M6", "M7", "M8", "M9", "M10", "M11", "M12"],
    "passion": ["P1", "P2", "P3", "P4", "P5", "P6"],
    # V3.1: A1-A10 (questionnaire 2026.3). Older assessments have no A9/A10 and keep their stored A1-A8 score.
    "ability": ["A1", "A2", "A3", "A4", "A5", "A6", "A7", "A8", "A9", "A10"],
}
# V3.1 competency indicators, shown beside the talent scores (never extra Nine-Box inputs)
MASTER_MANY_ITEMS = ["A9", "A10"]   # 一专多能 = average of A9 and A10, N/O excluded
VALUE_CREATION_ITEM = "P6"          # 价值创造 indicator
# (Leadership / Area Manager averages moved to Section 2.0 Role Effectiveness: see role_effectiveness())

# ---------------------------------------------------------------- thresholds (DO NOT MODIFY)
HIGH_MIN = 4.20     # High   4.20 - 5.00
MEDIUM_MIN = 3.00   # Medium 3.00 - <4.20 ; Low below 3.00 (HQ 17 Dec 2026: was 3.20, aligned with the score bands)

# ---------------------------------------------------------------- Core Talent rule (DO NOT MODIFY)
CORE_MIN_MINDSET = 4.2
CORE_MIN_PASSION = 4.2
CORE_MIN_ABILITY = 4.2
# Talent-development item of the Core Talent rule. It was A9 in the 21-question set; in the V3.0
# 26-question set the same item (人才培养 / helps colleagues improve) is A8. Validated in calibration.
CORE_DEV_ITEM = "A8"
CORE_MIN_DEV_ITEM = 4.0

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
# CONFIRM: a Mindset item (M1-M12) rated at or below this is a SEVERE culture risk
SEVERE_RISK_MAX_ITEM_RATING = 1
# CONFIRM: culture risk (non-severe) if any heat-map culture dimension is below this,
# or any Mindset item is rated at or below CULTURE_RISK_MAX_ITEM_RATING
CULTURE_RISK_DIMENSION_BELOW = MEDIUM_MIN
CULTURE_RISK_MAX_ITEM_RATING = 2


def _avg(values):
    """Unrounded mean (V3.0: classify on unrounded values, round only for display). N/O (None) excluded."""
    vals = [v for v in values if v is not None]
    if not vals:
        return None
    return sum(vals) / len(vals)


# Score bands for display (HQ, 17 Dec 2026): 1-1.9 Low, 2-2.9 Mid-Low, 3-3.9 Mid, 4-4.9 Mid-High, 5 High.
# Display labels only: the Nine Box keeps the approved HIGH_MIN / MEDIUM_MIN thresholds.
BANDS = [(5.0, "HIGH"), (4.0, "MID_HIGH"), (3.0, "MID"), (2.0, "MID_LOW"), (1.0, "LOW")]


def band(score):
    if score is None:
        return None
    for floor, code in BANDS:
        if score >= floor:
            return code
    return "LOW"


def level(score):
    if score is None:
        return None
    s = score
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
    out["a8"] = ratings.get(CORE_DEV_ITEM)
    out["master_many"] = _avg([ratings.get(q) for q in MASTER_MANY_ITEMS])
    out["value_creation"] = ratings.get(VALUE_CREATION_ITEM)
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
        return v is None or v < m
    if below(talent["mindset"], CORE_MIN_MINDSET):
        fails.append("MINDSET")
    if below(talent["passion"], CORE_MIN_PASSION):
        fails.append("PASSION")
    if below(talent["ability"], CORE_MIN_ABILITY):
        fails.append("ABILITY")
    if below(talent.get("a8"), CORE_MIN_DEV_ITEM):
        fails.append("A8")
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


def communication(ratings):
    """Section 1.4: average of C1-C7 (N/O excluded), its level, and the items rated at or below
    COMMUNICATION_RISK_MAX. Separate: never used by Mindset, Passion, Ability, culture or the Nine Box."""
    import questionnaire as qn
    qs = qn.QUESTIONS["COMMUNICATION"]
    vals = [ratings.get(q) for q in qs]
    if all(q not in ratings for q in qs):
        return None                         # assessment from before section 1.4 existed
    score = _avg(vals)
    flagged = [q for q, v in zip(qs, vals) if v is not None and v <= qn.COMMUNICATION_RISK_MAX]
    return {"score": score, "level": level(score), "items_rated": sum(v is not None for v in vals),
            "risk": bool(flagged), "flagged": flagged}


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
