-- Sprint 2 SQL Aggregates & Grouping (MySQL 9.0)
USE medical_coding;

-- 1. Count codes per code_set
SELECT cs.code_set_id, cs.`system`, cs.version, COUNT(c.code) AS total_codes
FROM code_set cs
LEFT JOIN code c ON c.code_set_id = cs.code_set_id
GROUP BY cs.code_set_id, cs.`system`, cs.version;

-- 2. Encounter counts by setting and status
SELECT setting, status, COUNT(*) AS encounter_count
FROM encounter
GROUP BY setting, status
HAVING COUNT(*) >= 1;

-- 3. Average suggestion confidence per encounter (handling NULLs with COALESCE)
SELECT
  e.enc_id,
  e.patient_ref,
  COUNT(s.sugg_id) AS suggestion_count,
  COALESCE(ROUND(AVG(s.confidence), 3), 0.000) AS avg_confidence
FROM encounter e
LEFT JOIN suggestion s ON s.enc_id = e.enc_id
GROUP BY e.enc_id, e.patient_ref;

-- 4. Classify queries using CASE
SELECT
  query_id,
  enc_id,
  status,
  CASE
    WHEN status = 'closed' THEN 'Resolved'
    WHEN status = 'escalated' THEN 'Escalated to Advisor'
    WHEN due_at < NOW() THEN 'Overdue'
    ELSE 'Active'
  END AS query_state
FROM query;
