USE coding;

SELECT
    e.enc_id,
    e.patient_ref,
    e.status,
    n.author_role,
    n.text AS clinical_note
FROM encounter e
INNER JOIN note n
ON e.enc_id = n.enc_id;

SELECT
    e.enc_id,
    e.patient_ref,
    e.status,
    d.drg_code,
    d.drg_version
FROM encounter e
LEFT JOIN drg_result d
ON e.enc_id = d.enc_id;

SELECT
    e.patient_ref,
    s.code,
    c.description,
    s.confidence,
    s.status
FROM encounter e
INNER JOIN suggestion s
ON e.enc_id = s.enc_id
INNER JOIN code c
ON s.code = c.code
AND s.code_set_id = c.code_set_id;



SELECT
    status,
    COUNT(*) AS total_encounters
FROM encounter
GROUP BY status;


SELECT
    COUNT(*) AS total_suggestions,
    ROUND(AVG(confidence), 3) AS average_confidence,
    MIN(confidence) AS lowest_confidence,
    MAX(confidence) AS highest_confidence,
    SUM(CASE WHEN confidence < 0.80 THEN 1 ELSE 0 END)
        AS low_confidence_count
FROM suggestion;


SELECT
    e.enc_id,
    e.patient_ref,
    COUNT(s.sugg_id) AS total_suggestions
FROM encounter e
INNER JOIN suggestion s
ON e.enc_id = s.enc_id
GROUP BY e.enc_id, e.patient_ref
HAVING COUNT(s.sugg_id) > 1;

SELECT
    enc_id,
    code,
    confidence,
    status
FROM suggestion
WHERE confidence < (
    SELECT AVG(confidence)
    FROM suggestion
);

SELECT
    e.enc_id,
    e.patient_ref,
    e.status
FROM encounter e
WHERE e.status = 'final'
AND e.setting = 'inpatient'
AND NOT EXISTS (
    SELECT 1
    FROM drg_result d
    WHERE d.enc_id = e.enc_id
);