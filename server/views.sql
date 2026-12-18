-- ---------------------------------------------------------------- analytics views (AI / BI ready)
-- One row per submitted assessment with every score flattened.
DROP VIEW IF EXISTS v_official_results;
DROP VIEW IF EXISTS v_assessment_flat;
CREATE VIEW v_assessment_flat AS
SELECT a.id AS assessment_id, c.year, c.period, a.cycle_id,
       a.employee_id, e.employee_no, a.reviewer_type, a.reviewer_employee_id,
       a.outlet_id, o.code AS outlet_code, o.country_code, a.department_id, d.code AS department_code,
       a.position_code, t.mindset, t.passion, t.ability, t.leadership, t.area_manager, t.a9, t.a8, t.master_many, t.value_creation,
       t.mindset_level, t.passion_level, t.ability_level,
       n.box_code, n.core_gate_passed, n.culture_risk, n.severe_culture_risk,
       a.biggest_strength, a.biggest_development, a.submitted_at, a.questionnaire_version
FROM assessments a
JOIN review_cycles c ON c.id = a.cycle_id
JOIN employees e     ON e.id = a.employee_id
JOIN outlets o       ON o.id = a.outlet_id
JOIN departments d   ON d.id = a.department_id
LEFT JOIN talent_scores t    ON t.assessment_id = a.id
LEFT JOIN nine_box_results n ON n.assessment_id = a.id
WHERE a.status = 'SUBMITTED' AND a.superseded_by IS NULL;   -- a reopened-and-resubmitted assessment keeps its row

-- The official result per employee per cycle: the latest submitted MANAGER assessment.
-- (Self / peer / direct-report reviews are kept for 360 comparison but do not set the box.)
CREATE VIEW v_official_results AS
SELECT f.* FROM v_assessment_flat f
WHERE f.reviewer_type = 'MANAGER'
  AND f.assessment_id = (
      SELECT MAX(a2.id) FROM assessments a2
      WHERE a2.employee_id = f.employee_id AND a2.cycle_id = f.cycle_id
        AND a2.reviewer_type = 'MANAGER' AND a2.status = 'SUBMITTED' AND a2.superseded_by IS NULL);

