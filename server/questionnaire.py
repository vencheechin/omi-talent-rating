"""Questionnaire and lookup definitions (codes only — all text lives in i18n/*.json).

These are the finalised OMI definitions. Do not redesign; change wording only in the
translation dictionaries.
"""

SECTIONS = [
    # code, seq, condition rule
    ("MINDSET", 1, "ALL"),
    ("PASSION", 2, "ALL"),
    ("ABILITY", 3, "ALL"),
    ("LEADERSHIP", 4, "OIC_OR_ABOVE"),
    ("AREA_MANAGER", 5, "AREA_MANAGER"),
]

QUESTIONS = {
    "MINDSET": ["M1", "M2", "M3", "M4", "M5", "M6"],
    "PASSION": ["P1", "P2", "P3", "P4", "P5", "P6"],
    "ABILITY": ["A1", "A2", "A3", "A4", "A5", "A6", "A7", "A8", "A9"],
    "LEADERSHIP": ["L1", "L2", "L3", "L4", "L5", "L6"],
    "AREA_MANAGER": ["AM1", "AM2", "AM3", "AM4", "AM5", "AM6", "AM7", "AM8"],
}

# Rating scale: code -> numeric value (N/O = Not Observed = no value)
RATING_SCALE = [("5", 5), ("4", 4), ("3", 3), ("2", 2), ("1", 1), ("NO", None)]
RATING_VALUES = dict(RATING_SCALE)

# Positions: code, rank, is_oic_or_above, is_area_manager
POSITIONS = [
    ("FOH", 1, 0, 0),
    ("BOH", 1, 0, 0),
    ("MOD", 2, 0, 0),
    ("HQ_STAFF", 2, 0, 0),
    ("SUPERVISOR", 3, 0, 0),
    ("OIC", 4, 1, 0),
    ("AREA_MANAGER", 5, 1, 1),
    ("HQ_MANAGER", 5, 1, 0),
    ("DIC", 6, 1, 0),
    ("EXECUTIVE", 7, 1, 0),
]

# Role standard (HQ, 16 Dec 2026): minimum Mindset AND Passion score expected for each position group.
# Applied as a check and a risk flag; it does not change Nine Box or talent classification.
ROLE_STANDARD_MIN = {"SENIOR": 4.0, "OIC": 3.5, "STAFF": 3.0}
ROLE_STANDARD_GROUP = {
    "AREA_MANAGER": "SENIOR", "HQ_STAFF": "SENIOR", "HQ_MANAGER": "SENIOR",   # "Area Manager and HQ staff"
    "DIC": "SENIOR", "EXECUTIVE": "SENIOR",                                    # CONFIRM: all HQ positions at 4.0
    "OIC": "OIC",
    "FOH": "STAFF", "BOH": "STAFF", "MOD": "STAFF", "SUPERVISOR": "STAFF",      # CONFIRM: Supervisor and MOD count as staff
}

REVIEWER_TYPES = ["SELF", "MANAGER", "PEER", "DIRECT_REPORT"]

CYCLE_PERIODS = ["Q1", "Q2", "Q3", "Q4", "H1", "H2"]

STRENGTH_OPTIONS = [
    "ALTRUISM", "GRATITUDE", "GROWTH_MINDSET", "NVC", "LONG_TERM_THINKING",
    "CULTURE_INFLUENCE", "OWNERSHIP", "VALUE_CREATION", "PROBLEM_SOLVING",
    "TALENT_DEVELOPMENT", "LEARNING_AGILITY", "CONTINUOUS_IMPROVEMENT",
]

PIPELINE_ROLES = ["SUPERVISOR", "OIC", "AREA_MANAGER", "HQ_MANAGER", "DIC", "SUCCESSOR"]
READINESS = ["6M", "12M", "24M"]
TURNOVER_RISK = ["LOW", "MEDIUM", "HIGH"]

ROLES = ["EMPLOYEE", "MANAGER", "DEPT_MANAGER", "DIC", "COO", "CEO"]

TEXT_FIELD_MAX = 200


def sections_for_position(position):
    """Return the section codes shown for a position dict
    ({'is_oic_or_above': 0/1, 'is_area_manager': 0/1})."""
    out = []
    for code, _seq, rule in SECTIONS:
        if rule == "ALL":
            out.append(code)
        elif rule == "OIC_OR_ABOVE" and position.get("is_oic_or_above"):
            out.append(code)
        elif rule == "AREA_MANAGER" and position.get("is_area_manager"):
            out.append(code)
    return out


def questions_for_position(position):
    return [q for s in sections_for_position(position) for q in QUESTIONS[s]]
