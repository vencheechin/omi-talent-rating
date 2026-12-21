# OMI Talent Rating System — v3.0

Responsive web app (desktop + mobile) for OMI talent assessments, scoring, Nine Box and HQ dashboards,
in English and 简体中文 (Traditional Chinese was removed at HQ request; no `zh-Hant` dictionary).

## Run it

Needs only Python 3.9+ (no packages, no build step).

```bash
python3 server/app.py --port 8860 --db data/omi.db --seed --demo
```

`--demo` turns on the password-free account picker (one test account per permission level). Without it the app
asks for employee number + password. Set a first (temporary) password with
`python3 server/app.py --db data/omi.db --set-password OMI0001`; the person must change it at first sign-in.

Open http://127.0.0.1:8860. `--seed` loads the real organisation from the org chart (OMI HQ plus OMI 380,
OMI Chatswood, OMI Chadstone and OMI Canberra) **plus sample outlet teams**: fictional staff, every name tagged
"(Demo)", with 2 years of sample quarterly assessments. Real people never get sample ratings.
For go-live use `seed.run(con, demo_staff=False)`: the real organisation only, no ratings, and run without `--demo`.

Tests: `python3 -m unittest discover -s tests`

## Structure

| Path | What it is |
|---|---|
| `server/schema.sql` | All tables (codes only, no display text) + analytics views |
| `server/questionnaire.py` | Questions, sections, conditions, dropdown option codes |
| `server/scoring.py` | Culture / talent scores, thresholds, Core Talent rule, Nine Box. Pure functions |
| `server/access.py` | Data scope (own downline / granted outlets; organisation-wide with `VIEW_ORG`) |
| `server/perms.py` | 9 permission levels and their capabilities; per-person overrides |
| `server/auth.py` | Passwords (PBKDF2), 12-hour sessions, sign-in throttling |
| `server/audit.py` | Append-only audit log |
| `server/router.py` | Route table + `need(cap)` server-side permission check |
| `server/workflow.py` | Assignments, drafts, submit, reopen, results release, development plans, calibration, confidence |
| `server/admin_api.py` | Every Admin Portal API (`/api/admin/...`), each permission-checked and scoped |
| `server/views.sql` | Analytics views (rebuilt at every start-up) |
| `server/assessments.py` | Validate, score, store; audit history |
| `server/analytics.py` | The 5 dashboards + `dashboard_aggregations` snapshot |
| `server/app.py` | JSON API (`/api/...`) + static web server |
| `i18n/en.json`, `zh-Hans.json` | **All** wording. Loaded into the `translations` table at start-up |
| `web/` | Front end (vanilla JS modules, no framework, no build) |

### Language
Every label, question, option, report and dashboard string comes from the dictionaries. Business data
stores codes (`CORE_TALENT`, `OIC`, `M3`…), never text. The language switch re-renders instantly and
keeps a half-filled assessment. To change wording, edit the JSON and restart. `tests/test_i18n.py`
fails if a language is missing a key.

### Roles
| Role | Sees | Can assess |
|---|---|---|
| Employee | own assessments | Self; Peer (same outlet/department); Direct Report (upward, own manager) |
| Manager | self + whole downline | Manager review of direct reports |
| Department Manager | own department (+ grants) | Manager review within scope |
| DIC | granted departments + outlets (`user_scopes`) | same |
| COO | everything | same |
| CEO | everything + data export | same |

Peer and upward reviews are anonymous to the person reviewed.

### Official result
An employee can have Self / Manager / Peer / Direct Report assessments in one cycle. **Dashboards use the
latest Manager assessment** per employee per cycle (`v_official_results`). The others are stored and
scored for 360 comparison.

### Data for HQ and future AI
- Every answer is structured (dropdowns). The only free text is two optional 200-character fields.
- `v_assessment_flat`: one row per assessment with every score. `/api/export/assessments` (COO/CEO) returns it as JSON.
- `dashboard_aggregations` is refreshed on every submit (per cycle × org/outlet/department/country).
- Organisation fields are snapshotted on each assessment, so history survives transfers and promotions.
- `assessment_history` keeps the submitted answers for audit and re-scoring.

### Moving to the cloud / PostgreSQL
The schema is portable SQL. Swap `INTEGER PRIMARY KEY` → `GENERATED ALWAYS AS IDENTITY`, `TEXT` dates →
`TIMESTAMPTZ`, and replace the single SQLite lock in `app.py` with a connection pool. The API is
token-based and returns JSON, so a mobile app can use it as-is.

## Online demo (GitHub Pages)
**https://vencheechin.github.io/omi-talent-rating/**

`docs/` is a static build: the same Python API (`server/*.py`) runs in the browser with Pyodide,
on a pre-seeded demo database. Nothing is sent to a server. Each visitor has their own copy, saved in that
browser, so two people do not see each other's entries. Add `?reset` to the address to start again from the demo data.
Rebuild after any change with `python3 tools/build_pages.py`, then commit `docs/`.
For a shared database, run `server/app.py` on a cloud host instead (see "Cloud / database ready").

**Speed:** the page answers from a copy of earlier answers kept in the browser, while Python starts in the
background, and fills that copy with the usual pages as soon as Python is ready. The sign-in list and texts are
prebuilt. Any change you submit clears the copy. Every build gets a new version number in all file addresses,
so a browser never mixes an old and a new build.

## Org Chart module (standalone)
`server/orgchart.py` owns organisation structure; every other module reads it through its helpers
(`downline`, `direct_reports`, `chain`, `unit_and_below`, `responsibilities`, `chart`).
- **Master data:** the separate **OMI Org Chart** system (`Desktop/Claude Folder/OMI Org Chart`, `data/org_chart.json`),
  which every OMI ERP module reads; transcribed from *OMI Group Org Chart 020226.pdf* (chart dated 15 Oct 2025).
  It holds 20 people, 9 departments, 8 sub-departments, 5 outlets and 62 functions, each with In-Charge / 2nd In-Charge / Successor.
  Change the chart there, then re-import here with `python3 server/orgchart.py --sync --db data/omi.db`.
  `org/org_chart.json` is a synced copy for the online site and computers without the master: never edit it by hand.
  `tools/build_pages.py` refreshes it before every build (set `OMI_ORG_CHART` if the master lives elsewhere).
- **Screens:** *Org Chart* menu (everyone): Structure, People (reporting line, reports, responsibilities) and Coverage
  (functions with no 2nd In-Charge, unassigned functions, how many functions each person carries).
- **Used by:** talent scope (Manager = downline, Department Manager = own department **including sub-departments**),
  Personal Happiness scope (direct reports), reviewer types, profiles ("Position in organisation").
- **People:** only the people on the chart (no fictional staff, no generated ratings). Outlet staff are added as
  real employees when HQ provides the list.

### Org chart items for HQ to confirm
1. **Reporting lines** marked `"derived": true` were not drawn on the chart and were worked out from who is in charge
   of what (e.g. Kun, Kenny and Vannie → Aggie Ye; Hee → Billy). They are flagged in the app.
   **17 Dec 2026 roster change:** Louise Tan, Luan and Ivy removed. Their reports moved up (Kenny, Vannie → Aggie Ye;
   Yoshi, Ton → Billy Thong). Legal & Compliance has no head, and Social Media/PR (ZH), Graphic Design, QR Delivery and
   OMI Sushi have no person in charge (shown as vacant). **Albus** added: Supervisor, OMI 380, Retail Ops, reports to Ray (confirm).
2. ~~"Mod"~~ **Confirmed:** Mod = *Manager on Duty* (a role, not a person).
3. "Billy", "Colin", "Aggie" and "Teo" in function boxes are assumed to be Billy Thong, Colin Lau, Aggie Ye and the IT head Teo.
4. Matcha Bar has no one named. Strategy and Retail Ops functions have no one named, so they fall to the department head.
5. System roles: Ven Chin = CEO, Ray = COO, Aggie Ye = CMO (Chief Marketing Officer; system role Department Manager for Branding & Marketing), other department heads = Department Manager, people with reports = Manager.
   No one is assigned the DIC role yet.

## V3.0: two portals (17 Dec 2026)

**Admin Portal** (`#/admin`, sidebar): dashboard KPIs with filters, employee management (add / edit with history /
CSV import), assessment cycles (dates, generate assignments, remind, reopen with reason, close, **release results**),
all assessments, development follow-up, Nine-Box & calibration, 360 comparison by group with *n*, culture analytics
("Insufficient data" below 3 people), talent analytics, happiness (aggregate only, groups under 5 hidden),
HQ reports (CSV / Excel), questions (change → approval by a second person → new questionnaire version),
read-only scoring rules, permissions, settings and audit log.

**Employee Portal** (`#/me`, top bar): My Dashboard, My Assessments (assigned only), a step-by-step form
(info → 1.0 → 2.0 → 3.0 Self only → review) with **drafts**, read-only after submit, evidence (type + note)
required for ratings 1 and 5, no live Nine-Box; history showing released results only; private happiness and
growth journey; **My Team** for anyone with direct reports (recommend development, propose a Nine-Box box).

**Permission levels** (`server/perms.py`): Super Admin, HQ Admin/HR, CEO, COO, CMO, DIC, Area Manager, OIC,
Employee. Admin Portal by default: Super Admin, HQ Admin, CEO, COO. Every capability can be granted or removed
per person in *Permissions* (with a reason; audited; you cannot remove your own permission rights; only a Super Admin
grants Super Admin). Levels of org-chart people come from `"level"` / `"grant"` in `org/org_chart.json`
(first import only; after that, change them in the app).

**Results release.** Until HQ releases a cycle, nobody without organisation-wide access sees scores or feedback
from it. **Calibration** never overwrites: the system box, the manager's proposed box and the final box are stored
separately with who / when / why. **Confidence** (High / Medium / Low) is *provisional*: completeness,
observability, evidence, reviewer agreement and calibration, equally weighted, until HQ approves a method.
Reminders are in-app only (no email yet).

Acceptance tests 1–16: `tests/test_v3_acceptance.py` (one account per level, all through the real API).

## Admin settings: reviewer names
Who can change Settings is the `MANAGE_SETTINGS` capability (see Permissions).
*Settings* chooses, for **Same level (Peer)**, **Subordinate** and **Superior (Manager)** reviews, whether
the person being reviewed sees the reviewer's name or "Anonymous". Defaults: peers and subordinates anonymous,
superior named. The change applies at once, to past and new reviews. Managers and HQ with access always see names.
Reviewers see a note on the form telling them whether their name will be shown.

## 360° assessment
Every employee profile has a **360° view** (`#/360/<id>`) comparing Self, Manager, Peer and Subordinate
(Direct Report) ratings for one cycle:
- **Individual ratings**: every rater's answer to every question, and each rater's own scores and Nine Box.
- **Average ratings** per group, with the number of raters and the spread within the group (±).
- **Variance between groups**: Gap = Self − Others, and Spread = highest − lowest group average.
- **Alignment score** (0–100): 100 − 25 × the average absolute Self-vs-Others gap across all questions.
  Shown overall and per section.
- **Blind-spot detection**: *Blind spot* (self 1.0+ higher than others), *Hidden strength* (others 1.0+ higher),
  *Agreed strength* (both ≥ 4.20), *Agreed development area* (both < 3.00).
- "Others" weights the Manager, Peer and Subordinate groups equally.
- Peer and subordinate raters are anonymous to the person being reviewed. Managers in scope see names.

The 360° view is analysis only. It never changes an assessment's scores or the official (Manager) result.
Its settings are in `server/three_sixty.py` (marked `CONFIRM`).

## 3.0 Personal Happiness & Growth Journey
- Shown **only when Reviewer Type = Self**. The server refuses it on any other reviewer type.
- Stored in separate tables (`wealth_responses`, `growth_profiles`, `growth_skills`). `scoring.py` never reads them,
  so Mindset, Passion, Ability, Nine Box and talent classification are unaffected (a test checks this).
- All dropdowns are required on a Self assessment. Additional skills: 0–5 checkboxes.
- **Personal Happiness Dashboard** (`#/happy/...`): Five Types of Wealth heat map (filter by outlet, department,
  position, country), wealth trends (quarter / half / year), growth interest, Master In One progress by department.
- **Permissions (narrower than talent data):** Employee = self; Manager = self + direct reports only;
  Department Manager / DIC = their department(s); COO / CEO = organisation. Someone outside this scope sees a
  "not visible" note on the profile and no Section 3.0 on the assessment report.
- Employee profiles show **Talent Rating** and **Personal Growth** as separate panels.

## Three separate layers (amendment, 16 Dec 2026)
| Layer | Who | Determines |
|---|---|---|
| **1.0 Universal Assessment** | everyone, same 26 questions (M1–M12, P1–P6, A1–A8) + 1.4 Communication (C1–C7, own score) | Mindset, Passion, Ability, six culture scores, Nine Box |
| **2.0 Role Effectiveness** | by position / job title: 2.1 OIC (6), 2.2 Area Manager (8), 2.3 HQ Manager (6), 2.4 DIC (8), 2.5 COO (8), 2.6 CMO (8) | promotion readiness, leadership evaluation, succession |
| **3.0 Personal Happiness & Growth** | Self only | happiness and personal development |

- 2.0 is stored in `role_scores`, never read by talent scoring, Nine Box or the Core gate (test `test_layers`).
  COO and CMO sets follow the job title; the others follow the position. FOH, BOH, MOD, Supervisor, HQ Staff and the CEO get no 2.0 set.
- On screen the sections are numbered per layer: 1.1 Mindset, 1.2 Passion, 1.3 Ability, then **2.1** for whichever
  role set applies (each person sees only one). The 2.1–2.6 numbers above are the role sets' reference codes.
- The old "Leadership (L1–L6)" section is replaced by 2.1 OIC; the Area Manager set (AM1–AM8) is now 2.2.
- **Profile** shows 1.0, 2.0, the 360° comparison and 3.0 together.
- **360° comparison:** Self / Manager / Peer / Subordinate / Organisation average for Mindset, Passion and Ability.
  Self at least 1.0 above a group = **Potential Blind Spot**; 1.0 below = **Hidden Strength**.
- **Assessment Alignment:** Self↔Manager, Self↔Peer, Self↔Subordinate, Manager↔Peer, Manager↔Subordinate.
  Alignment % = 100 − 25 × average gap per question; High ≥ 85 %, Medium ≥ 70 %, Low below.
- **Culture Analytics:** the 6 culture dimensions by outlet, department or country, as a heat map.
- **Succession:** Supervisor, OIC, Area Manager, HQ Manager, DIC, COO successor, CMO successor × ready in 6 / 12 / 24 months, with names.

## Role standard (minimum Mindset & Passion)
Set by HQ on 16 Dec 2026, in `server/questionnaire.py` (`ROLE_STANDARD_*`):

| Position group | Mindset and Passion must each be at least |
|---|---|
| Area Manager and HQ (HQ Staff, HQ Manager, DIC, Executive) | 4.0 |
| OIC | 3.5 |
| Outlet staff (FOH, BOH, MOD, Supervisor) | 3.0 |

Shown on every assessment report (✓ / ✕), on the profile (warning under the score) and as the
**Below role standard** flag on the High Risk dashboard. It is a check only: Nine Box and talent classification are unchanged.
**Confirm:** whether all HQ positions (not only HQ Staff) use 4.0, and whether Supervisor and MOD count as staff (3.0).

## Rating guide
Mindset, Passion and Ability each show HQ's High / Medium / Low criteria above their questions. The guide says
5 = High, 3–4 = Medium, 1–2 = Low (`crit.*` keys in i18n). Leadership and Area Manager sections keep the generic 1–5 guide.
Thresholds: High ≥ 4.20, Medium 3.00 to below 4.20, Low below 3.00 (Medium lowered from 3.20 by HQ on 17 Dec 2026,
so someone rated all 3s is Medium, as the guide describes).

Fonts: English uses EB Garamond (loaded from the jsDelivr / Fontsource CDN), enlarged 112% so English letters
match the visual size of Chinese characters. Chinese uses the system serif (Songti SC / Noto Serif SC).

## Items for HQ to confirm

The finalised model in the specification is implemented unchanged. The specification does not state the
items below. Each one is a single setting in `server/scoring.py` (marked `CONFIRM`):

1. **Nine Box axes.** The grid uses Mindset (rows) × Ability (columns), in the order the boxes are listed
   (Core Talent, Potential Stock, Seedling / Main Force, Reliable Member, Learner / High Risk Talent,
   Clock-In Group, Mismatch Talent). This matches "High Risk = Low Mindset, High Ability".
2. **Failed Core Talent rule.** Someone in the Core Talent cell who fails the rule (Passion < 4.2,
   A8 Talent Development < 4.0 or not observed (A9 in the earlier 21-question set; checked in calibration), or severe culture risk) is placed in **Potential Stock**.
3. **Severe culture risk** = any Mindset item (M1–M12) rated 1.
4. **Culture risk** (High Risk dashboard) = any Mindset item rated 2 or below, or any of the six culture
   dimensions below 3.00.
5. **N/O** answers are left out of every average. If every source item is N/O, the score is blank.
6. **Turnover risk and pipeline readiness** are not in the questionnaire. Managers set them on the
   High Risk and Talent Pipeline dashboards (tables `turnover_risk`, `talent_pipeline`).
7. **Chinese names of the Nine Box boxes** (核心人才, 潜力股, 幼苗, 主力军, 可靠成员, 学习者, 高风险人才,
   打卡族, 错配人才) should be checked against OMI's own Chinese terms.
8. **V3.0 questionnaire (version 2026.2).** The exact 26 HQ questions: Mindset M1–M12 (six culture scores, two items
   each), Passion P1–P6, Ability A1–A8. Averages exclude N/O and are unrounded for classification; scores show
   "Insufficient Data" when nothing was rated. The 21-question set (2026.1) is archived (`qv.2026.1.*` wording,
   `questionnaire.ARCHIVE`); old assessments show the wording they were answered with.
   **Score bands** (display only): 1–1.9 Low, 2–2.9 Mid-Low, 3–3.9 Mid, 4–4.9 Mid-High, 5 High. The Nine Box keeps
   High ≥ 4.20; Medium starts at **3.00** (HQ, 17 Dec 2026, was 3.20) so it matches the bands.
   **Evidence** is optional on every question (HQ instruction, 17 Dec 2026); set `EVIDENCE_REQUIRED` in
   `server/questionnaire.py` to `("1", "5")` to require it again.
   **1.4 Communication Behaviours** (C1–C7, from "Communication Behaviours We Avoid at OMI") are answered by everyone
   but are not among the 26: own score, risk flag when an item is rated 1–2, never in the Nine Box.
   Acceptance checks: `tests/test_v3_questionnaire.py`.
9. **Confidence method** (above) is provisional.

## Branding
Colours and fonts follow the OMI Branding Style Guide (05 Oct 2026 edition): Cream, Navy, Olive,
Ochre, Garamond / Noto Serif. They are all CSS variables at the top of `web/css/app.css`.
