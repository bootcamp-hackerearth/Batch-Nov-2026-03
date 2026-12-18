-- Report 1: Pending coder worklist
-- LEFT JOIN, COUNT, GROUP BY, COALESCE and subqueries

SELECT
    e.enc_id,
    COALESCE(s.suggestion_count, 0) AS suggestion_count,
    COALESCE(q.open_queries, 0) AS open_queries
FROM encounter e
LEFT JOIN (
    SELECT enc_id, COUNT(*) AS suggestion_count
    FROM suggestion
    WHERE status = 'pending'
    GROUP BY enc_id
) s ON e.enc_id = s.enc_id
LEFT JOIN (
    SELECT enc_id, COUNT(*) AS open_queries
    FROM `query`
    WHERE status IN ('open', 'escalated')
    GROUP BY enc_id
) q ON e.enc_id = q.enc_id
WHERE e.status <> 'final'
  AND COALESCE(s.suggestion_count, 0) > 0
ORDER BY e.enc_id;


-- Report 2: Coding suggestions with reference code information
-- INNER JOIN across encounter, suggestion, code and code_set

SELECT
    e.enc_id,
    e.setting,
    s.code,
    cs.system,
    cs.version,
    s.confidence,
    s.status
FROM encounter e
INNER JOIN suggestion s
    ON e.enc_id = s.enc_id
INNER JOIN code c
    ON s.code_set_id = c.code_set_id
    AND s.code = c.code
INNER JOIN code_set cs
    ON c.code_set_id = cs.code_set_id
ORDER BY e.enc_id, s.code;


-- Report 3: Encounter and suggestion statistics
-- Aggregate functions and LEFT JOIN

SELECT
    e.setting,
    COUNT(DISTINCT e.enc_id) AS encounter_count,
    COUNT(s.sugg_id) AS total_suggestions,
    SUM(CASE WHEN s.status = 'accepted'
        THEN 1 ELSE 0 END) AS accepted_count,
    SUM(CASE WHEN s.status = 'rejected'
        THEN 1 ELSE 0 END) AS rejected_count,
    SUM(CASE WHEN s.status = 'pending'
        THEN 1 ELSE 0 END) AS pending_count,
    SUM(CASE WHEN s.status = 'queried'
        THEN 1 ELSE 0 END) AS queried_count
FROM encounter e
LEFT JOIN suggestion s
    ON e.enc_id = s.enc_id
GROUP BY e.setting
ORDER BY e.setting;


-- Report 4: Reference code-set validity by encounter date
-- Correlated subquery using the relevant service date

SELECT
    e.enc_id,
    s.code,
    cs.version,
    CASE
        WHEN e.setting = 'inpatient'
        THEN e.discharge_date
        ELSE e.dos
    END AS reference_date,
    CASE WHEN EXISTS (
        SELECT 1
        FROM code_set valid_cs
        WHERE valid_cs.code_set_id = s.code_set_id
          AND (
              CASE
                  WHEN e.setting = 'inpatient'
                  THEN e.discharge_date
                  ELSE e.dos
              END
          ) BETWEEN valid_cs.effective_from
                AND valid_cs.effective_to
    ) THEN 'VALID'
      ELSE 'INVALID'
    END AS code_set_validity
FROM encounter e
INNER JOIN suggestion s
    ON e.enc_id = s.enc_id
INNER JOIN code_set cs
    ON s.code_set_id = cs.code_set_id
ORDER BY e.enc_id, s.code;
