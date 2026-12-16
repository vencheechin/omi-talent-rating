"""Questionnaire and lookup definitions (codes only — all text lives in i18n/*.json).

These are the finalised OMI definitions. Do not redesign; change wording only in the
translation dictionaries.
"""

# Section 1.0 Universal Assessment (everyone) determines Mindset, Passion, Ability and Nine Box.
# Section 2.0 Role Effectiveness (by position / job title) is for promotion readiness, leadership
# evaluation and succession only: it never affects Mindset, Passion, Ability or Nine Box.
# Section 3.0 Personal Happiness & Growth (Self only) lives in growth.py.
SECTIONS = [
    # code, seq, condition rule ("ALL" or "ROLE:<role set>")
    ("MINDSET", 1, "ALL"),
    ("PASSION", 2, "ALL"),
    ("ABILITY", 3, "ALL"),
    ("ROLE_OIC", 4, "ROLE:OIC"),                     # 2.1
    ("ROLE_AREA_MANAGER", 5, "ROLE:AREA_MANAGER"),   # 2.2
    ("ROLE_HQ_MANAGER", 6, "ROLE:HQ_MANAGER"),       # 2.3
    ("ROLE_DIC", 7, "ROLE:DIC"),                     # 2.4
    ("ROLE_COO", 8, "ROLE:COO"),                     # 2.5
    ("ROLE_CMO", 9, "ROLE:CMO"),                     # 2.6
]
UNIVERSAL_SECTIONS = ["MINDSET", "PASSION", "ABILITY"]

QUESTIONS = {
    "MINDSET": ["M1", "M2", "M3", "M4", "M5", "M6"],
    "PASSION": ["P1", "P2", "P3", "P4", "P5", "P6"],
    "ABILITY": ["A1", "A2", "A3", "A4", "A5", "A6", "A7", "A8", "A9"],
    "ROLE_OIC": ["OIC1", "OIC2", "OIC3", "OIC4", "OIC5", "OIC6"],
    "ROLE_AREA_MANAGER": ["AM1", "AM2", "AM3", "AM4", "AM5", "AM6", "AM7", "AM8"],
    "ROLE_HQ_MANAGER": ["HQ1", "HQ2", "HQ3", "HQ4", "HQ5", "HQ6"],
    "ROLE_DIC": ["DIC1", "DIC2", "DIC3", "DIC4", "DIC5", "DIC6", "DIC7", "DIC8"],
    "ROLE_COO": ["COO1", "COO2", "COO3", "COO4", "COO5", "COO6", "COO7", "COO8"],
    "ROLE_CMO": ["CMO1", "CMO2", "CMO3", "CMO4", "CMO5", "CMO6", "CMO7", "CMO8"],
}

# Which role set (Section 2.x) a person gets: job title first (COO, CMO), then position.
ROLE_SETS = ["OIC", "AREA_MANAGER", "HQ_MANAGER", "DIC", "COO", "CMO"]
ROLE_SET_BY_TITLE = {"COO": "COO", "CMO": "CMO"}
ROLE_SET_BY_POSITION = {"OIC": "OIC", "AREA_MANAGER": "AREA_MANAGER", "HQ_MANAGER": "HQ_MANAGER", "DIC": "DIC"}


def role_set(position_code, job_title=None):
    return ROLE_SET_BY_TITLE.get(job_title or "") or ROLE_SET_BY_POSITION.get(position_code or "")


def role_section(rs):
    return "ROLE_" + rs if rs else None

# Rating scale: code -> numeric value (N/O = Not Observed = no value)
RATING_SCALE = [("5", 5), ("4", 4), ("3", 3), ("2", 2), ("1", 1), ("NO", None)]
RATING_VALUES = dict(RATING_SCALE)

# Version of the question set in use; stored on every assessment. A wording change approved in the
# Admin Portal creates the next version (questionnaire_versions); history keeps the old wording.
VERSION = "2026.1"

# V3.0 6.2: a rating of 1 or 5 needs evidence: a type and a short note
EVIDENCE_REQUIRED = ("1", "5")
EVIDENCE_TYPES = ["DIRECT_OBSERVATION", "KPI_RECORD", "CUSTOMER_FEEDBACK", "SOP_QUALITY_RECORD",
                  "COACHING_TRAINING_RECORD", "PROJECT_RESULT", "OTHER_DOCUMENTED"]
EVIDENCE_NOTE_MAX = 200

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

PIPELINE_ROLES = ["SUPERVISOR", "OIC", "AREA_MANAGER", "HQ_MANAGER", "DIC", "COO_SUCCESSOR", "CMO_SUCCESSOR", "SUCCESSOR"]
READINESS = ["6M", "12M", "24M"]
TURNOVER_RISK = ["LOW", "MEDIUM", "HIGH"]

ROLES = ["EMPLOYEE", "MANAGER", "DEPT_MANAGER", "DIC", "COO", "CEO"]

TEXT_FIELD_MAX = 200


def sections_for(position_code, job_title=None):
    """Section codes shown: 1.0 universal sections + the person's 2.x role section (if any)."""
    rs = role_set(position_code, job_title)
    return UNIVERSAL_SECTIONS + ([role_section(rs)] if rs else [])


def questions_for(position_code, job_title=None):
    return [q for s in sections_for(position_code, job_title) for q in QUESTIONS[s]]


def universal_questions():
    return [q for s in UNIVERSAL_SECTIONS for q in QUESTIONS[s]]
