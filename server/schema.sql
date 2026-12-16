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
    is_admin        INTEGER NOT NULL DEFAULT 0      -- system admin (Settings); set from org_chart.json "admin"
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
    code            TEXT PRIMARY KEY,           -- M1..M6, P1..P6, A1..A9, L1..L6, AM1..AM8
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
    a9              REAL,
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

-- ---------------------------------------------------------------- analytics views (AI / BI ready)
-- One row per submitted assessment with every score flattened.
CREATE VIEW IF NOT EXISTS v_assessment_flat AS
SELECT a.id AS assessment_id, c.year, c.period, a.cycle_id,
       a.employee_id, e.employee_no, a.reviewer_type, a.reviewer_employee_id,
       a.outlet_id, o.code AS outlet_code, o.country_code, a.department_id, d.code AS department_code,
       a.position_code, t.mindset, t.passion, t.ability, t.leadership, t.area_manager, t.a9,
       t.mindset_level, t.passion_level, t.ability_level,
       n.box_code, n.core_gate_passed, n.culture_risk, n.severe_culture_risk,
       a.biggest_strength, a.biggest_development, a.submitted_at
FROM assessments a
JOIN review_cycles c ON c.id = a.cycle_id
JOIN employees e     ON e.id = a.employee_id
JOIN outlets o       ON o.id = a.outlet_id
JOIN departments d   ON d.id = a.department_id
LEFT JOIN talent_scores t    ON t.assessment_id = a.id
LEFT JOIN nine_box_results n ON n.assessment_id = a.id
WHERE a.status = 'SUBMITTED';

-- The official result per employee per cycle: the latest submitted MANAGER assessment.
-- (Self / peer / direct-report reviews are kept for 360 comparison but do not set the box.)
CREATE VIEW IF NOT EXISTS v_official_results AS
SELECT f.* FROM v_assessment_flat f
WHERE f.reviewer_type = 'MANAGER'
  AND f.assessment_id = (
      SELECT MAX(a2.id) FROM assessments a2
      WHERE a2.employee_id = f.employee_id AND a2.cycle_id = f.cycle_id
        AND a2.reviewer_type = 'MANAGER' AND a2.status = 'SUBMITTED');

-- ---------------------------------------------------------------- 3.0 Personal Happiness & Growth Journey
-- Collected ONLY on Self assessments. Kept in separate tables and never read by the talent
-- scoring engine: it does not affect Mindset, Passion, Ability, Nine Box or talent classification.
CREATE TABLE IF NOT EXISTS wealth_responses (
    assessment_id   INTEGER NOT NULL REFERENCES assessments(id) ON DELETE CASCADE,
    wealth_code     TEXT NOT NULL CHECK (wealth_code IN ('TIME','RELATIONSHIP','PHYSICAL','MENTAL','MONEY')),
    satisfaction    INTEGER NOT NULL CHECK (satisfaction BETWEEN 1 AND 5),
    progress_code   TEXT NOT NULL CHECK (progress_code IN ('SIG_WORSE','SLIGHT_WORSE','NO_CHANGE','IMPROVED','SIG_IMPROVED')),
    priority_code   TEXT NOT NULL CHECK (priority_code IN ('HIGH','MEDIUM','LOW')),
    PRIMARY KEY (assessment_id, wealth_code)
);

CREATE TABLE IF NOT EXISTS growth_profiles (
    assessment_id   INTEGER PRIMARY KEY REFERENCES assessments(id) ON DELETE CASCADE,
    core_skill      TEXT NOT NULL,
    current_level   TEXT NOT NULL CHECK (current_level IN ('APPRENTICE','GROWTH_MINDSET','VALUE_CREATOR','MASTERY')),
    target_level    TEXT NOT NULL CHECK (target_level IN ('APPRENTICE','GROWTH_MINDSET','VALUE_CREATOR','MASTERY')),
    priority_wealth TEXT NOT NULL,
    priority_skill  TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS growth_skills (
    assessment_id   INTEGER NOT NULL REFERENCES assessments(id) ON DELETE CASCADE,
    skill_code      TEXT NOT NULL,              -- "Additional skills I want to develop" (max 5)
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
