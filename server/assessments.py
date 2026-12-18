"""Assessment validation, scoring and persistence."""
import json

import growth
import questionnaire as qn
import scoring
from db import current_version, now, one, rows


class ValidationError(Exception):
    def __init__(self, errors):
        super().__init__("validation failed")
        self.errors = errors


def position_row(con, code):
    return one(con, "SELECT * FROM positions WHERE code = ?", (code,))


def ratings_from_codes(answers, question_codes):
    """answers: {question_code: rating_code}. Returns {question_code: int|None}."""
    return {q: qn.RATING_VALUES.get(answers.get(q)) for q in question_codes}


def job_title(con, employee_id):
    r = one(con, "SELECT job_title FROM employees WHERE id = ?", (employee_id,)) if employee_id else None
    return r["job_title"] if r else None


def role_set_for(con, payload):
    return qn.role_set(payload.get("position_code"), job_title(con, payload.get("employee_id")))


def preview(con, payload):
    codes = qn.questions_for(payload.get("position_code"), job_title(con, payload.get("employee_id")))
    answers = payload.get("answers") or {}
    ratings = ratings_from_codes(answers, codes)
    res = scoring.score_assessment(ratings)          # Section 1.0 (talent)
    res["role"] = scoring.role_effectiveness(ratings, role_set_for(con, payload))   # Section 2.0, separate
    return res


def validate(con, payload, require_evidence=True, version=None):
    errs = {}
    def need(field, sql, args):
        if not payload.get(field) or not one(con, sql, args):
            errs[field] = "required"
    need("employee_id", "SELECT id FROM employees WHERE id = ?", (payload.get("employee_id"),))
    need("outlet_id", "SELECT id FROM outlets WHERE id = ?", (payload.get("outlet_id"),))
    need("department_id", "SELECT id FROM departments WHERE id = ?", (payload.get("department_id"),))
    need("position_code", "SELECT code FROM positions WHERE code = ?", (payload.get("position_code"),))
    need("reviewer_type", "SELECT code FROM reviewer_types WHERE code = ?", (payload.get("reviewer_type"),))
    need("period", "SELECT 1 WHERE ? IN ('Q1','Q2','Q3','Q4','H1','H2')", (payload.get("period"),))
    need("year", "SELECT 1 WHERE CAST(? AS INTEGER) BETWEEN 2020 AND 2100", (payload.get("year"),))
    for f in ("biggest_strength", "biggest_development"):   # one of the 17 approved competencies (archived codes refused)
        if payload.get(f) not in qn.STRENGTH_OPTIONS:
            errs[f] = "required"
    for f in ("outstanding_example", "development_example", "value_evidence"):
        v = payload.get(f) or ""
        if len(v) > qn.TEXT_FIELD_MAX:
            errs[f] = "too_long"
    if payload.get("value_outcome") and payload["value_outcome"] not in qn.VALUE_OUTCOMES:
        errs["value_outcome"] = "invalid"
    pos = position_row(con, payload.get("position_code") or "")
    answers = payload.get("answers") or {}
    if pos:
        for q in qn.questions_for(pos["code"], job_title(con, payload.get("employee_id")), version):
            if answers.get(q) not in qn.RATING_VALUES:
                errs["q." + q] = "required"
            else:
                ev = (payload.get("evidence") or {}).get(q) or {}
                note = (ev.get("note") or "").strip()
                if require_evidence and answers[q] in qn.EVIDENCE_REQUIRED and (ev.get("type") not in qn.EVIDENCE_TYPES or not note):
                    errs["ev." + q] = "required"
                elif len(note) > qn.EVIDENCE_NOTE_MAX:
                    errs["ev." + q] = "too_long"
                elif any(ev.get(k) and ev.get(k) not in allowed for k, allowed in qn.EVIDENCE_FIELDS.items()):
                    errs["ev." + q] = "invalid"
    # Section 3.0 (Self only) — validated and stored separately; never part of talent scoring
    errs.update(growth.validate(payload.get("reviewer_type"), payload.get("growth")))
    if errs:
        raise ValidationError(errs)
    return pos


def get_or_create_cycle(con, year, period):
    year = int(year)
    c = one(con, "SELECT * FROM review_cycles WHERE year = ? AND period = ?", (year, period))
    if c:
        return c["id"]
    starts = {"Q1": ("01-01", "03-31"), "Q2": ("04-01", "06-30"), "Q3": ("07-01", "09-30"),
              "Q4": ("10-01", "12-31"), "H1": ("01-01", "06-30"), "H2": ("07-01", "12-31")}[period]
    cur = con.execute("INSERT INTO review_cycles(year, period, start_date, end_date) VALUES (?,?,?,?)",
                      (year, period, "%d-%s" % (year, starts[0]), "%d-%s" % (year, starts[1])))
    return cur.lastrowid


def save(con, payload, reviewer_employee_id, user_id, submitted_at=None, refresh=True, require_evidence=True,
         supersedes=None, version=None):
    """Validate, score and store one submitted assessment. Returns new assessment id.
    supersedes: id of a reopened assessment this one replaces (the old row is kept, marked superseded)."""
    # version: only for imports / demo history of an ARCHIVED questionnaire; the API always uses the live one
    version = version if version in qn.ARCHIVE else None
    pos = validate(con, payload, require_evidence, version)
    cycle_id = get_or_create_cycle(con, payload["year"], payload["period"])
    rs = role_set_for(con, payload)
    codes = qn.questions_for(pos["code"], job_title(con, payload.get("employee_id")), version)
    answers = payload["answers"]
    ts = submitted_at or now()
    cur = con.execute("""
        INSERT INTO assessments(cycle_id, employee_id, reviewer_employee_id, reviewer_type, outlet_id,
            department_id, position_code, role_set, biggest_strength, biggest_development, outstanding_example,
            development_example, status, created_by_user_id, submitted_at, questionnaire_version, value_outcome,
            value_evidence)
        VALUES (?,?,?,?,?,?,?,?,?,?,?,?,'SUBMITTED',?,?,?,?,?)""", (
        cycle_id, int(payload["employee_id"]), reviewer_employee_id, payload["reviewer_type"],
        int(payload["outlet_id"]), int(payload["department_id"]), payload["position_code"], rs,
        payload["biggest_strength"], payload["biggest_development"],
        (payload.get("outstanding_example") or "").strip() or None,
        (payload.get("development_example") or "").strip() or None, user_id, ts, version or current_version(con),
        # value-creation outcome only applies when Value Creation (P05) is the primary strength
        payload.get("value_outcome") if payload["biggest_strength"] == "P05" else None,
        ((payload.get("value_evidence") or "").strip() or None) if payload["biggest_strength"] == "P05" else None))
    aid = cur.lastrowid
    ev = payload.get("evidence") or {}
    def evf(q, k):
        e = ev.get(q) or {}
        if k in qn.EVIDENCE_FIELDS:
            return e.get(k) if e.get(k) in qn.EVIDENCE_FIELDS[k] else None
        return (e.get("note") or "").strip() or None
    con.executemany(
        """INSERT INTO responses(assessment_id, question_code, rating_code, rating_value, evidence_type, evidence_note,
           evidence_level, evidence_action, evidence_outcome) VALUES (?,?,?,?,?,?,?,?,?)""",
        [(aid, q, answers[q], qn.RATING_VALUES[answers[q]], evf(q, "type"), evf(q, "note"), evf(q, "level"),
          evf(q, "action"), evf(q, "outcome")) for q in codes])
    if supersedes:
        con.execute("UPDATE assessments SET superseded_by = ? WHERE id = ?", (aid, supersedes))
    ratings = ratings_from_codes(answers, codes)
    write_scores(con, aid, scoring.score_assessment(ratings))            # Section 1.0
    role = scoring.role_effectiveness(ratings, rs)                       # Section 2.0 (separate table)
    if role:
        con.execute("INSERT OR REPLACE INTO role_scores(assessment_id, role_set, score, level, items_rated) VALUES (?,?,?,?,?)",
                    (aid, role["role_set"], role["score"], role["level"], role["items_rated"]))
    if payload["reviewer_type"] == "SELF":
        growth.save(con, aid, payload["growth"])
    con.execute("INSERT INTO assessment_history(assessment_id, action, user_id, at, payload_json) VALUES (?,?,?,?,?)",
                (aid, "SUBMITTED", user_id, ts, json.dumps({"answers": answers, "growth": payload.get("growth")})))
    con.execute("""UPDATE reviewers SET status='COMPLETED', assessment_id=? WHERE cycle_id=? AND employee_id=?
                   AND reviewer_employee_id=? AND reviewer_type=?""",
                (aid, cycle_id, int(payload["employee_id"]), reviewer_employee_id, payload["reviewer_type"]))
    if refresh:
        import analytics
        analytics.refresh_aggregations(con, cycle_id)
    return aid


def write_scores(con, aid, res):
    t, nb, risk = res["talent"], res["nine_box"], res["risk"]
    con.execute("DELETE FROM culture_scores WHERE assessment_id = ?", (aid,))
    con.executemany("INSERT INTO culture_scores(assessment_id, dimension, score, items_rated) VALUES (?,?,?,?)",
                    [(aid, d, v["score"], v["items_rated"]) for d, v in res["culture"].items()])
    con.execute("""INSERT OR REPLACE INTO talent_scores(assessment_id, mindset, passion, ability, leadership,
                   area_manager, a8, master_many, value_creation, mindset_level, passion_level, ability_level)
                   VALUES (?,?,?,?,?,?,?,?,?,?,?,?)""",
                (aid, t["mindset"], t["passion"], t["ability"], None, None, t["a8"], t.get("master_many"), t.get("value_creation"),
                 t["mindset_level"], t["passion_level"], t["ability_level"]))
    con.execute("""INSERT OR REPLACE INTO nine_box_results(assessment_id, box_code, core_gate_passed,
                   core_gate_fail_reasons, culture_risk, severe_culture_risk, culture_risk_reasons)
                   VALUES (?,?,?,?,?,?,?)""",
                (aid, nb["box"], int(nb["core_gate_passed"]), json.dumps(nb["core_gate_fail_reasons"]),
                 int(risk["culture_risk"]), int(risk["severe"]), json.dumps(risk["reasons"])))


def detail(con, aid):
    a = one(con, """
        SELECT a.*, c.year, c.period, e.full_name AS employee_name, e.employee_no,
               r.full_name AS reviewer_name, o.name AS outlet_name, o.country_code, d.code AS department_code
        FROM assessments a
        JOIN review_cycles c ON c.id = a.cycle_id
        JOIN employees e ON e.id = a.employee_id
        JOIN employees r ON r.id = a.reviewer_employee_id
        JOIN outlets o ON o.id = a.outlet_id
        JOIN departments d ON d.id = a.department_id
        WHERE a.id = ?""", (aid,))
    if not a:
        return None
    resp = rows(con, """SELECT question_code, rating_code, evidence_type, evidence_note, evidence_level, evidence_action,
                        evidence_outcome FROM responses WHERE assessment_id = ?""", (aid,))
    a["responses"] = {r["question_code"]: r["rating_code"] for r in resp}
    a["evidence"] = {r["question_code"]: {"type": r["evidence_type"], "note": r["evidence_note"], "level": r["evidence_level"],
                                          "action": r["evidence_action"], "outcome": r["evidence_outcome"]}
                     for r in resp if any(r[k] for k in ("evidence_type", "evidence_note", "evidence_level",
                                                          "evidence_action", "evidence_outcome"))}
    a["communication"] = scoring.communication({r["question_code"]: qn.RATING_VALUES.get(r["rating_code"]) for r in resp})
    a["culture"] = {r["dimension"]: r["score"] for r in
                    rows(con, "SELECT dimension, score FROM culture_scores WHERE assessment_id = ?", (aid,))}
    a["talent"] = one(con, "SELECT * FROM talent_scores WHERE assessment_id = ?", (aid,))
    nb = one(con, "SELECT * FROM nine_box_results WHERE assessment_id = ?", (aid,)) or {}
    for k in ("core_gate_fail_reasons", "culture_risk_reasons"):
        nb[k] = json.loads(nb.get(k) or "[]")
    a["nine_box"] = nb
    a["role"] = one(con, "SELECT role_set, score, level, items_rated FROM role_scores WHERE assessment_id = ?", (aid,))
    t = a["talent"] or {}
    a["role_standard"] = scoring.role_standard(a["position_code"], t.get("mindset"), t.get("passion"))
    a["growth"] = growth.load(con, aid) if a["reviewer_type"] == "SELF" else None
    if a["growth"]:
        a["growth"]["summary"] = growth.summary(a["growth"])
    return a
