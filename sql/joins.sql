-- Sprint 2 SQL JOINs (MySQL 9.0)
USE medical_coding;

-- 1. INNER JOIN: Suggestions with encounter and code description
SELECT
  e.patient_ref,
  s.code,
  c.description,
  s.confidence,
  s.status
FROM suggestion s
INNER JOIN encounter e ON e.enc_id = s.enc_id
INNER JOIN code c ON c.code_set_id = s.code_set_id AND c.code = s.code;

-- 2. LEFT JOIN ... IS NULL: Encounters with no DRG result yet
SELECT e.enc_id, e.patient_ref, e.setting, e.status
FROM encounter e
LEFT JOIN drg_result d ON d.enc_id = e.enc_id
WHERE d.enc_id IS NULL;

-- 3. Self-join on code: Find codes sharing the same 3-character category in a code_set
SELECT
  c1.code_set_id,
  c1.code AS primary_code,
  c2.code AS related_code
FROM code c1
INNER JOIN code c2
  ON c1.code_set_id = c2.code_set_id
 AND LEFT(c1.code, 3) = LEFT(c2.code, 3)
 AND c1.code < c2.code
LIMIT 20;
