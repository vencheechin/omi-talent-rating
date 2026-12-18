"""Questionnaire and lookup definitions (codes only — all text lives in i18n/*.json).

These are the finalised OMI definitions. Do not redesign; change wording only in the
translation dictionaries.
"""

# Section 1.0 Universal Assessment (everyone) determines Mindset, Passion, Ability and Nine Box.
# Section 2.0 Role Effectiveness (by position / job title) is for promotion readiness, leadership
# evaluation and succession only: it never affects Mindset, Passion, Ability or Nine Box.
# Section 1.4 Communication Behaviours (everyone, added 17 Dec 2026 from "OMI Culture | Communication Journey:
# Communication Behaviours We Avoid at OMI"): its own Communication score and risk flag only. It is NOT part of
# Mindset, Passion, Ability, culture dimensions or the Nine Box.
# Section 3.0 Personal Happiness & Growth (Self only) lives in growth.py.
SECTIONS = [
    # code, seq, condition rule ("ALL" or "ROLE:<role set>")
    ("MINDSET", 1, "ALL"),
    ("PASSION", 2, "ALL"),
    ("ABILITY", 3, "ALL"),
    ("COMMUNICATION", 4, "ALL"),                     # 1.4
    ("ROLE_OIC", 5, "ROLE:OIC"),                     # 2.1
    ("ROLE_AREA_MANAGER", 6, "ROLE:AREA_MANAGER"),   # 2.2
    ("ROLE_HQ_MANAGER", 7, "ROLE:HQ_MANAGER"),       # 2.3
    ("ROLE_DIC", 8, "ROLE:DIC"),                     # 2.4
    ("ROLE_COO", 9, "ROLE:COO"),                     # 2.5
    ("ROLE_CMO", 10, "ROLE:CMO"),                    # 2.6
]
UNIVERSAL_SECTIONS = ["MINDSET", "PASSION", "ABILITY"]     # the 21 talent questions (scoring, Nine Box)
COMMON_SECTIONS = UNIVERSAL_SECTIONS + ["COMMUNICATION"]  # what everyone answers in 1.0

QUESTIONS = {
    # V3.0 26-question universal set (HQ amendment, 17 Dec 2026): exact wording in i18n q.<code>
    "MINDSET": ["M1", "M2", "M3", "M4", "M5", "M6", "M7", "M8", "M9", "M10", "M11", "M12"],
    "PASSION": ["P1", "P2", "P3", "P4", "P5", "P6"],
    # V3.1 (HQ, 18 Dec 2026): A9 一专 Master in One, A10 多能 Skilled in Many -> 28 universal questions
    "ABILITY": ["A1", "A2", "A3", "A4", "A5", "A6", "A7", "A8", "A9", "A10"],
    "COMMUNICATION": ["C1", "C2", "C3", "C4", "C5", "C6", "C7"],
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
V3_VERSION_NOTE = "V3.0: 26 universal questions (M1-M12, P1-P6, A1-A8) + 1.4 Communication (C1-C7)"
V31_VERSION_NOTE = "V3.1: 28 universal questions (A9 Master in One, A10 Skilled in Many added to Ability)"
VERSION_NOTES = [V3_VERSION_NOTE, V31_VERSION_NOTE]   # applied in order, once each (db.migrate)
# Earlier question sets, kept so old assessments show the wording and structure they were answered with.
# Wording lives in i18n under qv.<version>.<code>.
ARCHIVE = {
    "2026.1": {"MINDSET": ["M1", "M2", "M3", "M4", "M5", "M6"],
               "PASSION": ["P1", "P2", "P3", "P4", "P5", "P6"],
               "ABILITY": ["A1", "A2", "A3", "A4", "A5", "A6", "A7", "A8", "A9"]},
    # V3.0 26-question set (17 Dec 2026). A9 / A10 did not exist yet: its Ability = average A1-A8.
    "2026.2": {"MINDSET": ["M1", "M2", "M3", "M4", "M5", "M6", "M7", "M8", "M9", "M10", "M11", "M12"],
               "PASSION": ["P1", "P2", "P3", "P4", "P5", "P6"],
               "ABILITY": ["A1", "A2", "A3", "A4", "A5", "A6", "A7", "A8"]},
}
ARCHIVE_CODES = sorted({q for v in ARCHIVE.values() for qs in v.values() for q in qs})
# A Communication item rated 1 or 2 raises the communication risk flag (the behaviour "seriously harms staff happiness")
COMMUNICATION_RISK_MAX = 2

# V3.0 6.2: evidence (a type and a short note) can be added to any question, any rating.
# Optional everywhere (HQ decision, 17 Dec 2026): no rating requires it.
EVIDENCE_REQUIRED = ()
# V3.2 (Branding Direction 2.0): Behaviour -> Results -> Sustainable Impact. Four optional, mostly-dropdown
# evidence fields per question. EVIDENCE CLASSIFICATIONS ONLY: never a score, never converted into a rating.
EVIDENCE_LEVELS = ["BEHAVIOUR", "RESULT", "SUSTAINED", "INSUFFICIENT"]        # 证据类型
EVIDENCE_ACTIONS = ["HELPING", "RECOGNISING", "FEEDBACK", "RESPECTFUL", "LONG_TERM", "OWNERSHIP", "SOLVING",
                    "IMPROVING", "EXTRA_VALUE", "SHARING", "DEVELOPING", "SYSTEMS"]   # 实际表现
EVIDENCE_OUTCOMES = ["EFFICIENCY", "QUALITY", "CUSTOMER", "TEAM_CAPABILITY", "LESS_WASTE", "COLLABORATION",
                     "REUSABLE_METHOD", "INDEPENDENCE", "OPERATIONS", "OTHER_VERIFIABLE", "NO_RESULT"]   # 实际成果
# 支持证据 (source). Codes kept from V3.0 so old evidence stays readable.
EVIDENCE_TYPES = ["DIRECT_OBSERVATION", "KPI_RECORD", "CUSTOMER_FEEDBACK", "SOP_QUALITY_RECORD",
                  "COACHING_TRAINING_RECORD", "PROJECT_RESULT", "PEER_FEEDBACK", "SUBORDINATE_FEEDBACK",
                  "OTHER_DOCUMENTED"]
EVIDENCE_FIELDS = {"level": EVIDENCE_LEVELS, "action": EVIDENCE_ACTIONS, "outcome": EVIDENCE_OUTCOMES,
                   "type": EVIDENCE_TYPES}
# Evidence prompt (V3.2 9): a 1 or 5 opens the evidence panel. Still optional (HQ, 17-18 Dec 2026).
EVIDENCE_PROMPT_RATINGS = ["1", "5"]
# V3.2 3: five competencies with Behaviour / Results / Sustainable Impact guidance (i18n guide.<code>.<level>)
KEY_COMPETENCIES = {"VALUE_CREATION": ["P6"], "MASTER_MANY": ["A9", "A10"], "PEOPLE_DEV": ["A8"],
                    "SYSTEM_IMPROVEMENT": ["A7"], "CULTURE_INFLUENCE": ["M11", "M12"]}
KEY_COMPETENCY_OF = {q: c for c, qs in KEY_COMPETENCIES.items() for q in qs}
# V3.2 4: role-specific rating guidance (context only: no score). i18n rolefocus.<group>.<n>
ROLE_FOCUS_GROUP = {"FOH": "FRONTLINE", "BOH": "FRONTLINE", "MOD": "FRONTLINE", "SUPERVISOR": "FRONTLINE",
                    "OIC": "OIC", "AREA_MANAGER": "AREA_MANAGER", "HQ_MANAGER": "HQ_DIC", "DIC": "HQ_DIC"}
ROLE_FOCUS_BY_TITLE = {"COO": "EXEC", "CMO": "EXEC"}


def role_focus(position_code, job_title=None):
    return ROLE_FOCUS_BY_TITLE.get(job_title or "") or ROLE_FOCUS_GROUP.get(position_code or "")


# V3.1 4.3: when Value Creation (P05) is the primary strength: what was its main outcome? A claim, not proof.
VALUE_OUTCOMES = ["CUSTOMER_EXPERIENCE", "SALES", "COSTS", "EFFICIENCY", "QUALITY", "PROCESSES", "TEAM_CAPABILITY",
                  "INNOVATION", "OTHER"]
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

# Strength & Development Framework V2.0 (HQ, 17 Dec 2026): 17 approved competencies in three groups, used for
# Biggest Strength (最大优势) and Primary Development Priority (最重要的发展领域). Stored as these stable IDs;
# labels live in i18n comp.<ID>. Do not add, remove, rename or combine.
COMPETENCY_GROUPS = [
    ("MINDSET", ["M01", "M02", "M03", "M04", "M05", "M06"]),
    ("PASSION", ["P01", "P02", "P03", "P04", "P05"]),
    ("ABILITY", ["A01", "A02", "A03", "A04", "A05", "A06", "A07"]),   # A07 一专多能 (V3.1)
]
# Items behind each competency (for "previous vs current competency score" in development verification).
COMPETENCY_ITEMS = {"M01": ["M1", "M2"], "M02": ["M3", "M4"], "M03": ["M5", "M6"], "M04": ["M7", "M8"],
                    "M05": ["M9", "M10"], "M06": ["M11", "M12"], "P01": ["P1", "P2"], "P02": ["P3"], "P03": ["P4"],
                    "P04": ["P5"], "P05": ["P6"], "A01": ["A1", "A3"], "A02": ["A2"], "A03": ["A4"],
                    "A04": ["A5", "A6"], "A05": ["A7"], "A06": ["A8"], "A07": ["A9", "A10"]}
STRENGTH_OPTIONS = [c for _g, cs in COMPETENCY_GROUPS for c in cs]
# The earlier 12-option list: kept (inactive) so older assessments and plans still show their choice
ARCHIVED_STRENGTH_OPTIONS = [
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
    return COMMON_SECTIONS + ([role_section(rs)] if rs else [])


def questions_for(position_code, job_title=None, version=None):
    """Question codes in order. version: an archived questionnaire version (history / imports) uses its own
    universal set; anything else uses the live set."""
    arch = ARCHIVE.get(version or "")
    return [q for s in sections_for(position_code, job_title)
            for q in (arch.get(s, QUESTIONS[s]) if arch else QUESTIONS[s])]


def universal_questions():
    return [q for s in UNIVERSAL_SECTIONS for q in QUESTIONS[s]]


# Every live question code (all sections), in display order
ALL_QUESTIONS = [q for s, _seq, _rule in SECTIONS for q in QUESTIONS[s]]
