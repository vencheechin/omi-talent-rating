-- OMI Talent Rating System v1.0 — database schema
-- Written in portable SQL (SQLite today; runs on PostgreSQL with only the
-- type tweaks noted in README: INTEGER PRIMARY KEY -> SERIAL/IDENTITY, TEXT dates -> TIMESTAMP).
-- Business text (labels, questions, option names) is NOT stored here: every table
-- holds a stable CODE, and all language content lives in `translations`.

PRAGMA foreign_keys = ON;

-- ---------------------------------------------------------------- master data
CREATE TABLE IF NOT EXISTS countries (
    code            TEXT PRIMARY KEY            -- ISO code, label = translations 'country.<code>'
);

-- Org units (company, departments, sub-departments) are owned by the Org Chart module
-- (server/orgchart.py, master data in org/org_chart.json). Other modules read them.
CREATE TABLE IF NOT EXISTS departments (
    id              INTEGER PRIMARY KEY,
    code            TEXT NOT NULL UNIQUE,       -- label = 'department.<code>'
    kind            TEXT NOT NULL DEFAULT 'DEPARTMENT' CHECK (kind IN ('COMPANY','DEPARTMENT','SUB_DEPARTMENT')),
    parent_id       INTEGER REFERENCES departments(id),
    head_employee_id INTEGER,                   -- employees(id); no FK because of creation order
    tone            TEXT,                       -- brand colour name for the chart
    seq             INTEGER NOT NULL DEFAULT 0,
    active          INTEGER NOT NULL DEFAULT 1
);

CREATE TABLE IF NOT EXISTS outlets (
    id              INTEGER PRIMARY KEY,
    code            TEXT NOT NULL UNIQUE,
    name            TEXT NOT NULL,              -- proper noun, not translated
    country_code    TEXT NOT NULL REFERENCES countries(code),
    is_hq           INTEGER NOT NULL DEFAULT 0,
    active          INTEGER NOT NULL DEFAULT 1
);

CREATE TABLE IF NOT EXISTS positions (
    code            TEXT PRIMARY KEY,           -- FOH, BOH, MOD, SUPERVISOR, OIC, AREA_MANAGER, ...
    rank            INTEGER NOT NULL,           -- seniority order, for sorting / pipeline
    is_oic_or_above INTEGER NOT NULL DEFAULT 0, -- drives LEADERSHIP section
    is_area_manager INTEGER NOT NULL DEFAULT 0  -- drives AREA_MANAGER section
);

CREATE TABLE IF NOT EXISTS employees (
    id              INTEGER PRIMARY KEY,
    employee_no     TEXT NOT NULL UNIQUE,
    full_name       TEXT NOT NULL,
    outlet_id       INTEGER NOT NULL REFERENCES outlets(id),
    department_id   INTEGER NOT NULL REFERENCES departments(id),
    position_code   TEXT NOT NULL REFERENCES positions(code),
    job_title       TEXT,                       -- C-suite title from the org chart (CEO, COO, CMO); label = 'title.<code>'
    manager_id      INTEGER REFERENCES employees(id),
    hire_date       TEXT,
    status          TEXT NOT NULL DEFAULT 'ACTIVE' CHECK (status IN ('ACTIVE','INACTIVE'))
);
CREATE INDEX IF NOT EXISTS ix_employees_manager ON employees(manager_id);
CREATE INDEX IF NOT EXISTS ix_employees_outlet  ON employees(outlet_id);
CREATE INDEX IF NOT EXISTS ix_employees_dept    ON employees(department_id);

-- ---------------------------------------------------------------- users & access
CREATE TABLE IF NOT EXISTS users (
    id              INTEGER PRIMARY KEY,
    employee_id     INTEGER NOT NULL UNIQUE REFERENCES employees(id),
    role            TEXT NOT NULL CHECK (role IN ('EMPLOYEE','MANAGER','DEPT_MANAGER','DIC','COO','CEO')),
    preferred_lang  TEXT NOT NULL DEFAULT 'en',
    is_admin        INTEGER NOT NULL DEFAULT 0,     -- legacy flag (V3.0 uses perm_level + capabilities)
    perm_level      TEXT NOT NULL DEFAULT 'EMPLOYEE',  -- V3.0 permission level (perms.LEVELS)
    password_hash   TEXT,                           -- pbkdf2_sha256$iterations$salt$hash
    must_change_password INTEGER NOT NULL DEFAULT 0
);

-- Extra data scope for DIC / Department Manager (department and/or outlet grants)
CREATE TABLE IF NOT EXISTS user_scopes (
    user_id         INTEGER NOT NULL REFERENCES users(id),
    scope_type      TEXT NOT NULL CHECK (scope_type IN ('DEPARTMENT','OUTLET')),
    scope_id        INTEGER NOT NULL,
    PRIMARY KEY (user_id, scope_type, scope_id)
);

CREATE TABLE IF NOT EXISTS sessions (
    token           TEXT PRIMARY KEY,
    user_id         INTEGER NOT NULL REFERENCES users(id),
    created_at      TEXT NOT NULL
);

-- ---------------------------------------------------------------- questionnaire definition
CREATE TABLE IF NOT EXISTS question_sections (
    code            TEXT PRIMARY KEY,           -- MINDSET, PASSION, ABILITY, LEADERSHIP, AREA_MANAGER
    seq             INTEGER NOT NULL,
    condition_rule  TEXT NOT NULL               -- ALL | OIC_OR_ABOVE | AREA_MANAGER
);

CREATE TABLE IF NOT EXISTS questions (
    code            TEXT PRIMARY KEY,           -- M1..M12, P1..P6, A1..A8, C1..C7, role sets; archived codes (A9) inactive
    section_code    TEXT NOT NULL REFERENCES question_sections(code),
    seq             INTEGER NOT NULL,
    active          INTEGER NOT NULL DEFAULT 1  -- text = translations 'q.<code>'
);

CREATE TABLE IF NOT EXISTS rating_scale (
    code            TEXT PRIMARY KEY,           -- '5','4','3','2','1','NO'
    value           INTEGER,                    -- NULL for Not Observed
    seq             INTEGER NOT NULL
);

CREATE TABLE IF NOT EXISTS reviewer_types (
    code            TEXT PRIMARY KEY            -- SELF, MANAGER, PEER, DIRECT_REPORT
);

CREATE TABLE IF NOT EXISTS strength_options (
    code            TEXT PRIMARY KEY,           -- used for Biggest Strength / Biggest Development Area
    seq             INTEGER NOT NULL
);

-- ---------------------------------------------------------------- review cycles
CREATE TABLE IF NOT EXISTS review_cycles (
    id              INTEGER PRIMARY KEY,
    year            INTEGER NOT NULL,
    period          TEXT NOT NULL CHECK (period IN ('Q1','Q2','Q3','Q4','H1','H2')),
    start_date      TEXT NOT NULL,
    end_date        TEXT NOT NULL,
    status          TEXT NOT NULL DEFAULT 'OPEN' CHECK (status IN ('OPEN','CLOSED')),
    UNIQUE (year, period)
);

-- ---------------------------------------------------------------- reviewers (360 assignments)
CREATE TABLE IF NOT EXISTS reviewers (
    id                    INTEGER PRIMARY KEY,
    cycle_id              INTEGER NOT NULL REFERENCES review_cycles(id),
    employee_id           INTEGER NOT NULL REFERENCES employees(id),   -- person being reviewed
    reviewer_employee_id  INTEGER NOT NULL REFERENCES employees(id),
    reviewer_type         TEXT NOT NULL REFERENCES reviewer_types(code),
    status                TEXT NOT NULL DEFAULT 'PENDING' CHECK (status IN ('PENDING','COMPLETED')),
    assessment_id         INTEGER REFERENCES assessments(id),
    UNIQUE (cycle_id, employee_id, reviewer_employee_id, reviewer_type)
);

-- ---------------------------------------------------------------- assessments
CREATE TABLE IF NOT EXISTS assessments (
    id                    INTEGER PRIMARY KEY,
    cycle_id              INTEGER NOT NULL REFERENCES review_cycles(id),
    employee_id           INTEGER NOT NULL REFERENCES employees(id),
    reviewer_employee_id  INTEGER NOT NULL REFERENCES employees(id),
    reviewer_type         TEXT NOT NULL REFERENCES reviewer_types(code),
    -- organisation snapshot at time of assessment (history stays correct after transfers)
    outlet_id             INTEGER NOT NULL REFERENCES outlets(id),
    department_id         INTEGER NOT NULL REFERENCES departments(id),
    position_code         TEXT NOT NULL REFERENCES positions(code),
    role_set              TEXT,                 -- Section 2.0 role set used (OIC, AREA_MANAGER, HQ_MANAGER, DIC, COO, CMO)
    biggest_strength      TEXT NOT NULL REFERENCES strength_options(code),
    biggest_development   TEXT NOT NULL REFERENCES strength_options(code),
    outstanding_example   TEXT CHECK (outstanding_example IS NULL OR length(outstanding_example) <= 200),
    development_example   TEXT CHECK (development_example IS NULL OR length(development_example) <= 200),
    status                TEXT NOT NULL DEFAULT 'SUBMITTED' CHECK (status IN ('DRAFT','SUBMITTED')),
    created_by_user_id    INTEGER REFERENCES users(id),
    submitted_at          TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS ix_assess_cycle_emp ON assessments(cycle_id, employee_id);
CREATE INDEX IF NOT EXISTS ix_assess_reviewer  ON assessments(reviewer_employee_id);

CREATE TABLE IF NOT EXISTS responses (
    assessment_id   INTEGER NOT NULL REFERENCES assessments(id) ON DELETE CASCADE,
    question_code   TEXT NOT NULL REFERENCES questions(code),
    rating_code     TEXT NOT NULL REFERENCES rating_scale(code),
    rating_value    INTEGER,                    -- NULL when Not Observed
    PRIMARY KEY (assessment_id, question_code)
);

-- ---------------------------------------------------------------- computed results
CREATE TABLE IF NOT EXISTS culture_scores (
    assessment_id   INTEGER NOT NULL REFERENCES assessments(id) ON DELETE CASCADE,
    dimension       TEXT NOT NULL,              -- ALTRUISM, GRATITUDE, ..., TALENT_DEVELOPMENT
    score           REAL,                       -- NULL if every source item was N/O
    items_rated     INTEGER NOT NULL,
    PRIMARY KEY (assessment_id, dimension)
);

CREATE TABLE IF NOT EXISTS talent_scores (
    assessment_id   INTEGER PRIMARY KEY REFERENCES assessments(id) ON DELETE CASCADE,
    mindset         REAL,
    passion         REAL,
    ability         REAL,
    leadership      REAL,                       -- informational (OIC and above)
    area_manager    REAL,                       -- informational (Area Manager)
    a9              REAL,                       -- 21-question set (2026.1) only
    a8              REAL,                       -- V3.0: Core Talent development item
    mindset_level   TEXT,                       -- HIGH / MEDIUM / LOW
    passion_level   TEXT,
    ability_level   TEXT
);

CREATE TABLE IF NOT EXISTS nine_box_results (
    assessment_id        INTEGER PRIMARY KEY REFERENCES assessments(id) ON DELETE CASCADE,
    box_code             TEXT,                  -- CORE_TALENT ... MISMATCH_TALENT; NULL if not computable
    core_gate_passed     INTEGER NOT NULL,
    core_gate_fail_reasons TEXT,                -- JSON array of reason codes
    culture_risk         INTEGER NOT NULL,      -- any culture risk
    severe_culture_risk  INTEGER NOT NULL,
    culture_risk_reasons TEXT                   -- JSON array of reason codes
);

-- ---------------------------------------------------------------- history / audit
CREATE TABLE IF NOT EXISTS assessment_history (
    id              INTEGER PRIMARY KEY,
    assessment_id   INTEGER NOT NULL REFERENCES assessments(id) ON DELETE CASCADE,
    action          TEXT NOT NULL,              -- CREATED, SUBMITTED, RESCORED
    user_id         INTEGER REFERENCES users(id),
    at              TEXT NOT NULL,
    payload_json    TEXT
);

-- ---------------------------------------------------------------- talent pipeline
CREATE TABLE IF NOT EXISTS talent_pipeline (
    id                  INTEGER PRIMARY KEY,
    cycle_id            INTEGER NOT NULL REFERENCES review_cycles(id),
    employee_id         INTEGER NOT NULL REFERENCES employees(id),
    target_role         TEXT NOT NULL CHECK (target_role IN ('SUPERVISOR','OIC','AREA_MANAGER','HQ_MANAGER','DIC','COO_SUCCESSOR','CMO_SUCCESSOR','SUCCESSOR')),
    readiness           TEXT NOT NULL CHECK (readiness IN ('6M','12M','24M')),
    successor_for_id    INTEGER REFERENCES employees(id),  -- required when target_role = SUCCESSOR
    nominated_by_user_id INTEGER REFERENCES users(id),
    updated_at          TEXT NOT NULL,
    UNIQUE (cycle_id, employee_id, target_role)
);

-- Manager-rated turnover (flight) risk per employee per cycle — feeds the High Risk dashboard
CREATE TABLE IF NOT EXISTS turnover_risk (
    cycle_id            INTEGER NOT NULL REFERENCES review_cycles(id),
    employee_id         INTEGER NOT NULL REFERENCES employees(id),
    level               TEXT NOT NULL CHECK (level IN ('LOW','MEDIUM','HIGH')),
    updated_by_user_id  INTEGER REFERENCES users(id),
    updated_at          TEXT NOT NULL,
    PRIMARY KEY (cycle_id, employee_id)
);

-- ---------------------------------------------------------------- aggregations (BI / AI snapshot)
CREATE TABLE IF NOT EXISTS dashboard_aggregations (
    cycle_id        INTEGER NOT NULL REFERENCES review_cycles(id),
    group_type      TEXT NOT NULL,              -- ORG, OUTLET, DEPARTMENT, COUNTRY
    group_key       TEXT NOT NULL,
    metric          TEXT NOT NULL,              -- e.g. AVG_MINDSET, COUNT_BOX_CORE_TALENT, AVG_CULTURE_ALTRUISM
    value           REAL,
    computed_at     TEXT NOT NULL,
    PRIMARY KEY (cycle_id, group_type, group_key, metric)
);

-- ---------------------------------------------------------------- translations
CREATE TABLE IF NOT EXISTS translations (
    lang            TEXT NOT NULL CHECK (lang IN ('en','zh-Hans','zh-Hant')),
    key             TEXT NOT NULL,
    value           TEXT NOT NULL,
    PRIMARY KEY (lang, key)
);

-- Analytics views live in views.sql (dropped and re-created on start-up, after migrations).

-- ---------------------------------------------------------------- 3.0 Personal Happiness & Growth Journey
-- Collected ONLY on Self assessments. Kept in separate tables and never read by the talent
-- scoring engine: it does not affect Mindset, Passion, Ability, Nine Box or talent classification.
CREATE TABLE IF NOT EXISTS wealth_responses (
    assessment_id   INTEGER NOT NULL REFERENCES assessments(id) ON DELETE CASCADE,
    wealth_code     TEXT NOT NULL CHECK (wealth_code IN ('TIME','RELATIONSHIP','PHYSICAL','MENTAL','MONEY')),
    -- V3.1: participation is voluntary, so every answer may be skipped (NULL)
    satisfaction    INTEGER CHECK (satisfaction IS NULL OR satisfaction BETWEEN 1 AND 5),   -- W1 current
    target          INTEGER CHECK (target IS NULL OR target BETWEEN 1 AND 5),               -- W2 12-month target
    progress_code   TEXT CHECK (progress_code IS NULL OR progress_code IN ('SIG_WORSE','SLIGHT_WORSE','NO_CHANGE','IMPROVED','SIG_IMPROVED')),
    priority_code   TEXT CHECK (priority_code IS NULL OR priority_code IN ('HIGH','MEDIUM','LOW')),
    PRIMARY KEY (assessment_id, wealth_code)
);

CREATE TABLE IF NOT EXISTS growth_profiles (
    assessment_id   INTEGER PRIMARY KEY REFERENCES assessments(id) ON DELETE CASCADE,
    -- 一专 Master in One: primary expertise, current / target proficiency, progress (all optional, V3.1)
    core_skill      TEXT,
    current_level   TEXT CHECK (current_level IS NULL OR current_level IN ('APPRENTICE','GROWTH_MINDSET','VALUE_CREATOR','MASTERY')),
    target_level    TEXT CHECK (target_level IS NULL OR target_level IN ('APPRENTICE','GROWTH_MINDSET','VALUE_CREATOR','MASTERY')),
    core_progress   TEXT CHECK (core_progress IS NULL OR core_progress IN ('NOT_STARTED','IN_PROGRESS','DONE','FURTHER_IMPROVEMENT')),
    priority_wealth TEXT,
    priority_skill  TEXT
);

CREATE TABLE IF NOT EXISTS growth_skills (
    assessment_id   INTEGER NOT NULL REFERENCES assessments(id) ON DELETE CASCADE,
    skill_code      TEXT NOT NULL,              -- 多能 Skilled in Many: additional skills (max 5)
    current_level   TEXT CHECK (current_level IS NULL OR current_level IN ('APPRENTICE','GROWTH_MINDSET','VALUE_CREATOR','MASTERY')),
    target_level    TEXT CHECK (target_level IS NULL OR target_level IN ('APPRENTICE','GROWTH_MINDSET','VALUE_CREATOR','MASTERY')),
    progress        TEXT CHECK (progress IS NULL OR progress IN ('NOT_STARTED','IN_PROGRESS','DONE','FURTHER_IMPROVEMENT')),
    PRIMARY KEY (assessment_id, skill_code)
);

-- ---------------------------------------------------------------- org chart: functions and responsibilities
CREATE TABLE IF NOT EXISTS org_functions (
    id              INTEGER PRIMARY KEY,
    unit_id         INTEGER NOT NULL REFERENCES departments(id),
    code            TEXT NOT NULL,              -- label = 'orgfn.<code>'
    seq             INTEGER NOT NULL DEFAULT 0,
    UNIQUE (unit_id, code)
);
CREATE TABLE IF NOT EXISTS org_assignments (
    function_id     INTEGER NOT NULL REFERENCES org_functions(id) ON DELETE CASCADE,
    slot            TEXT NOT NULL CHECK (slot IN ('IN_CHARGE','SECOND','SUCCESSOR')),
    seq             INTEGER NOT NULL DEFAULT 0,
    employee_id     INTEGER REFERENCES employees(id),
    position_code   TEXT REFERENCES positions(code),   -- when the chart names a role, not a person (e.g. MOD)
    CHECK (employee_id IS NOT NULL OR position_code IS NOT NULL)
);
CREATE INDEX IF NOT EXISTS ix_org_assign_emp ON org_assignments(employee_id);
CREATE TABLE IF NOT EXISTS org_meta (
    key             TEXT PRIMARY KEY,
    value           TEXT
);

-- ---------------------------------------------------------------- admin settings (key/value)
CREATE TABLE IF NOT EXISTS app_settings (
    key                 TEXT PRIMARY KEY,
    value               TEXT NOT NULL,
    updated_by_user_id  INTEGER REFERENCES users(id),
    updated_at          TEXT
);

-- ---------------------------------------------------------------- Section 2.0 Role Effectiveness (separate from talent)
CREATE TABLE IF NOT EXISTS role_scores (
    assessment_id   INTEGER PRIMARY KEY REFERENCES assessments(id) ON DELETE CASCADE,
    role_set        TEXT NOT NULL,              -- OIC, AREA_MANAGER, HQ_MANAGER, DIC, COO, CMO
    score           REAL,
    level           TEXT,
    items_rated     INTEGER NOT NULL DEFAULT 0
);

-- ================================================================ V3.0
-- Capability overrides per person (grant / remove on top of their permission level)
CREATE TABLE IF NOT EXISTS user_capabilities (
    user_id         INTEGER NOT NULL REFERENCES users(id),
    capability      TEXT NOT NULL,
    allowed         INTEGER NOT NULL,
    updated_by      INTEGER,
    updated_at      TEXT,
    PRIMARY KEY (user_id, capability)
);

-- Append-only audit log
CREATE TABLE IF NOT EXISTS audit_log (
    id              INTEGER PRIMARY KEY,
    at              TEXT NOT NULL,
    user_id         INTEGER,
    action          TEXT NOT NULL,
    target_type     TEXT,
    target_id       TEXT,
    detail_json     TEXT
);
CREATE INDEX IF NOT EXISTS ix_audit_at ON audit_log(at);

-- Questionnaire versions: wording changes need explicit approval and create a new version
CREATE TABLE IF NOT EXISTS questionnaire_versions (
    version         TEXT PRIMARY KEY,
    status          TEXT NOT NULL CHECK (status IN ('ACTIVE','RETIRED','PROPOSED')),
    approved_by     INTEGER REFERENCES users(id),
    approved_at     TEXT,
    note            TEXT
);

-- Nine-Box calibration: system suggestion, manager proposal and final decision kept side by side.
-- Rows are only ever added; the latest FINAL row per employee/cycle is the calibrated result.
CREATE TABLE IF NOT EXISTS calibrations (
    id              INTEGER PRIMARY KEY,
    cycle_id        INTEGER NOT NULL REFERENCES review_cycles(id),
    employee_id     INTEGER NOT NULL REFERENCES employees(id),
    kind            TEXT NOT NULL CHECK (kind IN ('MANAGER_PROPOSED','FINAL')),
    system_box      TEXT,                       -- system suggestion at the time of the decision
    box_code        TEXT NOT NULL,
    justification   TEXT NOT NULL CHECK (length(justification) <= 500),
    decided_by      INTEGER NOT NULL REFERENCES users(id),
    decided_at      TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS ix_calib ON calibrations(cycle_id, employee_id);

-- Development tracking (strength, development area, action, owner, date, progress, follow-up)
CREATE TABLE IF NOT EXISTS development_plans (
    id              INTEGER PRIMARY KEY,
    employee_id     INTEGER NOT NULL REFERENCES employees(id),
    cycle_id        INTEGER NOT NULL REFERENCES review_cycles(id),
    strength        TEXT,
    development_area TEXT,
    action          TEXT NOT NULL CHECK (length(action) <= 200),
    responsible_employee_id INTEGER REFERENCES employees(id),
    target_date     TEXT,
    -- Q5 改善进度 (V3.1); ON_HOLD kept only for older plans
    progress        TEXT NOT NULL DEFAULT 'NOT_STARTED' CHECK (progress IN ('NOT_STARTED','IN_PROGRESS','DONE','FURTHER_IMPROVEMENT','ON_HOLD')),
    contribution_area TEXT CHECK (contribution_area IS NULL OR contribution_area IN ('PERSONAL','CUSTOMER','COMPANY')),  -- Q1 主要贡献领域
    contribution_component TEXT,                -- Q2 具体贡献项目 (one of the 15 Three Happiness components)
    value_outcome   TEXT,                       -- strength = P05: main value-creation outcome (a claim, not proof)
    value_evidence  TEXT CHECK (value_evidence IS NULL OR length(value_evidence) <= 200),
    -- V3.2 6: at the next cycle, did the previous development priority improve? (reviewer's judgement + evidence)
    verification    TEXT CHECK (verification IS NULL OR verification IN ('NOT_STARTED','NO_IMPROVEMENT','PARTIAL','ACHIEVED','SUSTAINED')),
    verification_note TEXT CHECK (verification_note IS NULL OR length(verification_note) <= 200),
    verified_cycle_id INTEGER REFERENCES review_cycles(id),
    verified_by     INTEGER REFERENCES users(id),
    follow_up       TEXT CHECK (follow_up IS NULL OR length(follow_up) <= 200),
    approval        TEXT NOT NULL DEFAULT 'PROPOSED' CHECK (approval IN ('PROPOSED','APPROVED','REJECTED')),
    created_by      INTEGER REFERENCES users(id),
    updated_at      TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS development_history (
    id              INTEGER PRIMARY KEY,
    plan_id         INTEGER NOT NULL REFERENCES development_plans(id),
    at              TEXT NOT NULL,
    user_id         INTEGER,
    snapshot_json   TEXT NOT NULL
);

-- Saved, unsubmitted answers for one assignment (reviewers row). Deleted on submission.
CREATE TABLE IF NOT EXISTS assessment_drafts (
    reviewer_id     INTEGER PRIMARY KEY REFERENCES reviewers(id),
    payload_json    TEXT NOT NULL,
    updated_at      TEXT NOT NULL
);

-- Employee record changes (position, outlet, department, reporting line, status) — never overwritten
CREATE TABLE IF NOT EXISTS employee_history (
    id              INTEGER PRIMARY KEY,
    employee_id     INTEGER NOT NULL REFERENCES employees(id),
    at              TEXT NOT NULL,
    user_id         INTEGER,
    field           TEXT NOT NULL,
    old_value       TEXT,
    new_value       TEXT,
    reason          TEXT
);

-- Question wording changes: proposed, then approved by a second person; approval creates a new version
CREATE TABLE IF NOT EXISTS question_changes (
    id              INTEGER PRIMARY KEY,
    question_code   TEXT NOT NULL REFERENCES questions(code),
    lang            TEXT NOT NULL,
    old_text        TEXT,
    new_text        TEXT NOT NULL,
    reason          TEXT,
    status          TEXT NOT NULL DEFAULT 'PROPOSED' CHECK (status IN ('PROPOSED','APPROVED','REJECTED')),
    proposed_by     INTEGER NOT NULL,
    proposed_at     TEXT NOT NULL,
    decided_by      INTEGER,
    decided_at      TEXT,
    version         TEXT
);
