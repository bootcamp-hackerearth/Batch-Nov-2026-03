USE coding;

-- All suggestions with their recorded version and the latest applicable version.
-- Keep missing reference matches visible. The latest effective start wins overlaps.
WITH worklist AS (
    SELECT e.enc_id, e.patient_ref, COALESCE(e.dos, e.discharge_date) AS service_date,
           s.sugg_id, s.status, s.confidence, s.code, s.code_set_id,
           CASE s.type WHEN 'dx' THEN 'ICD-10-CM' WHEN 'px' THEN 'ICD-10-PCS' END AS code_system
    FROM encounter e
    INNER JOIN suggestion s ON s.enc_id = e.enc_id
)
SELECT w.patient_ref, w.enc_id, w.sugg_id, w.status, w.confidence,
       w.service_date, w.code_system, w.code, c.description, recorded.version AS recorded_version,
       applicable.version AS applicable_version,
       CASE
           WHEN w.service_date IS NULL THEN 'Missing date'
           WHEN applicable.code_set_id IS NULL THEN 'No applicable version'
           WHEN c.code IS NULL THEN 'Missing code'
           WHEN recorded.code_set_id <> applicable.code_set_id THEN 'Review version'
           ELSE 'Match'
       END AS version_check
FROM worklist w
LEFT JOIN code c ON c.code_set_id = w.code_set_id AND c.code = w.code
LEFT JOIN code_set recorded ON recorded.code_set_id = w.code_set_id
LEFT JOIN code_set applicable ON applicable.code_set_id = (
    SELECT cs.code_set_id
    FROM code_set cs
    WHERE cs.`system` = w.code_system AND cs.effective_from <= w.service_date
      AND (cs.effective_to IS NULL OR cs.effective_to >= w.service_date)
    ORDER BY cs.effective_from DESC, cs.code_set_id DESC
    LIMIT 1
)
ORDER BY w.status, w.patient_ref, w.enc_id, w.sugg_id;

-- Self join showing any overlapping periods for the same coding system.
SELECT a.`system`, a.code_set_id AS first_set, b.code_set_id AS second_set
FROM code_set a
INNER JOIN code_set b ON b.`system` = a.`system` AND a.code_set_id < b.code_set_id
    AND (a.effective_to IS NULL OR b.effective_from <= a.effective_to)
    AND (b.effective_to IS NULL OR a.effective_from <= b.effective_to)
ORDER BY a.`system`, first_set, second_set;
