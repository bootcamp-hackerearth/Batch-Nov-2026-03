-- Sprint 2 SQL DML & Transaction Practice (MySQL 9.0)
USE medical_coding;

-- 1. Select active code sets
SELECT code_set_id, `system`, version, effective_from, effective_to
FROM code_set
ORDER BY effective_from DESC;

-- 2. Select encounters filtered by status
SELECT enc_id, patient_ref, setting, dos, status
FROM encounter
WHERE status IN ('open', 'suggested', 'queried')
ORDER BY dos DESC;

-- 3. Update encounter status safely with WHERE
UPDATE encounter
SET status = 'suggested'
WHERE enc_id = '00000000-0000-4000-8000-000000000001'
  AND status = 'open';

-- 4. Delete rejected suggestions safely with WHERE
DELETE FROM suggestion
WHERE enc_id = '00000000-0000-4000-8000-000000000001'
  AND status = 'rejected';

-- 5. Transaction with SAVEPOINT and ROLLBACK demonstration
START TRANSACTION;

INSERT INTO encounter (enc_id, patient_ref, setting, admit_date, discharge_date, dos, payer, status)
VALUES ('11111111-1111-4111-8111-111111111111', 'Patient/TX-DEMO', 'inpatient', '2025-05-12', '2025-05-15', '2025-05-12', 'Medicare Part A', 'open');

SAVEPOINT after_encounter;

-- Simulated error or unwanted change
UPDATE encounter
SET status = 'final'
WHERE enc_id = '11111111-1111-4111-8111-111111111111';

ROLLBACK TO SAVEPOINT after_encounter;
ROLLBACK;
