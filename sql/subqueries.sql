-- Sprint 2 SQL Subqueries, EXISTS & CTEs (MySQL 9.0)
USE medical_coding;

-- 1. Correlated subquery: Active code_set for each encounter's DOS
SELECT
  e.enc_id,
  e.patient_ref,
  e.dos,
  (
    SELECT cs.code_set_id
    FROM code_set cs
    WHERE cs.`system` = 'ICD10CM'
      AND e.dos BETWEEN cs.effective_from AND cs.effective_to
    LIMIT 1
  ) AS active_icd10cm_set
FROM encounter e;

-- 2. EXISTS: Encounters that have at least one open or escalated query
SELECT e.enc_id, e.patient_ref, e.status
FROM encounter e
WHERE EXISTS (
  SELECT 1
  FROM query q
  WHERE q.enc_id = e.enc_id
    AND q.status IN ('open', 'escalated')
);

-- 3. WITH CTE: Coder worklist summary
WITH worklist_counts AS (
  SELECT
    e.enc_id,
    e.patient_ref,
    e.status,
    COUNT(DISTINCT CASE WHEN s.status = 'pending' THEN s.sugg_id END) AS pending_suggestions,
    COUNT(DISTINCT CASE WHEN q.status IN ('open', 'escalated') THEN q.query_id END) AS open_queries
  FROM encounter e
  LEFT JOIN suggestion s ON s.enc_id = e.enc_id
  LEFT JOIN query q ON q.enc_id = e.enc_id
  GROUP BY e.enc_id, e.patient_ref, e.status
)
SELECT *
FROM worklist_counts
ORDER BY open_queries DESC, pending_suggestions DESC;
