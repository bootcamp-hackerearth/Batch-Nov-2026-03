-- MySQL 8. Run the whole file on a fresh connection to your local coding database.
-- Routine DDL implicitly commits. Do not run in a session with pending edits.
-- Requires CREATE ROUTINE, EXECUTE, ALTER ROUTINE and CREATE TEMPORARY TABLES.
USE coding;

DELIMITER $$
CREATE PROCEDURE pod03_f02_demo_39005cd_v2()
BEGIN
    DECLARE v_enc VARCHAR(36);
    DECLARE v_note VARCHAR(36);
    DECLARE v_sugg VARCHAR(36);
    DECLARE v_set VARCHAR(64);
    DECLARE v_duplicate BOOLEAN DEFAULT FALSE;
    DECLARE v_restored INT DEFAULT 0;
    DECLARE v_remaining INT DEFAULT 0;
    DECLARE EXIT HANDLER FOR SQLEXCEPTION
    BEGIN
        ROLLBACK;
        RESIGNAL;
    END;

    IF (SELECT COUNT(*) FROM information_schema.tables
        WHERE table_schema = 'coding' AND engine = 'InnoDB'
          AND table_name IN ('code_set','code','encounter','note','suggestion')) <> 5 THEN
        SIGNAL SQLSTATE '45000' SET MESSAGE_TEXT = 'Expected five InnoDB tables';
    END IF;

    SET v_enc = UUID();
    SET v_note = UUID();
    SET v_sugg = UUID();
    SET v_set = CONCAT('DEMO-', UUID());

    START TRANSACTION;
    INSERT INTO code_set (code_set_id, `system`, `version`, effective_from, effective_to)
    VALUES (v_set, 'ICD-10-CM', 'DEMO', '2025-04-01', '2025-09-30');
    INSERT INTO code (code_set_id, code, description, billable)
    VALUES (v_set, 'J189', 'Pneumonia, unspecified organism', 1);
    INSERT INTO encounter (enc_id, patient_ref, setting, dos, status)
    VALUES (v_enc, 'DEMO_F02', 'outpatient', '2025-06-05', 'open');
    INSERT INTO note (note_id, enc_id, author_role, text, signed_at)
    VALUES (v_note, v_enc, 'physician', 'Diagnosis: Pneumonia.', UTC_TIMESTAMP());
    INSERT INTO suggestion
        (sugg_id, enc_id, code, code_set_id, type, confidence, evidence_note_id,
         evidence_sentence_no, evidence_text, status)
    VALUES (v_sugg, v_enc, 'J189', v_set, 'dx', 0.950, v_note,
            1, 'Diagnosis: Pneumonia.', 'pending');
    UPDATE encounter SET status = 'suggested' WHERE enc_id = v_enc;

    SAVEPOINT suggestion_saved;
    DELETE FROM suggestion WHERE sugg_id = v_sugg AND enc_id = v_enc;
    IF ROW_COUNT() <> 1 THEN
        SIGNAL SQLSTATE '45000' SET MESSAGE_TEXT = 'Expected one demo deletion';
    END IF;
    ROLLBACK TO SAVEPOINT suggestion_saved;
    SELECT COUNT(*) INTO v_restored FROM suggestion
    WHERE sugg_id = v_sugg AND enc_id = v_enc;
    IF v_restored <> 1 THEN
        SIGNAL SQLSTATE '45000' SET MESSAGE_TEXT = 'Savepoint restore failed';
    END IF;

    -- Force a duplicate primary key. Only this statement may raise the expected 1062.
    BEGIN
        DECLARE CONTINUE HANDLER FOR 1062 SET v_duplicate = TRUE;
        INSERT INTO suggestion
            (sugg_id, enc_id, code, code_set_id, type, confidence, evidence_note_id,
             evidence_sentence_no, evidence_text, status)
        VALUES (v_sugg, v_enc, 'J189', v_set, 'dx', 0.950, v_note,
                1, 'Diagnosis: Pneumonia.', 'pending');
    END;
    ROLLBACK;

    SELECT (SELECT COUNT(*) FROM suggestion WHERE sugg_id = v_sugg)
         + (SELECT COUNT(*) FROM note WHERE note_id = v_note)
         + (SELECT COUNT(*) FROM encounter WHERE enc_id = v_enc)
         + (SELECT COUNT(*) FROM code WHERE code_set_id = v_set)
         + (SELECT COUNT(*) FROM code_set WHERE code_set_id = v_set)
    INTO v_remaining;
    IF NOT v_duplicate OR v_remaining <> 0 THEN
        SIGNAL SQLSTATE '45000' SET MESSAGE_TEXT = 'F-02 rollback verification failed';
    END IF;
    SELECT v_restored AS restored_at_savepoint, v_duplicate AS duplicate_1062_caught,
           v_remaining AS demo_rows_remaining, 'PASS' AS rollback_result;
END$$
DELIMITER ;

CALL pod03_f02_demo_39005cd_v2();
DROP PROCEDURE pod03_f02_demo_39005cd_v2;

-- Separate successful commit, confined to a connection-local temporary table.
CREATE TEMPORARY TABLE pod03_commit_demo_v2 (id INT PRIMARY KEY) ENGINE=InnoDB;
ALTER TABLE pod03_commit_demo_v2 ADD COLUMN result VARCHAR(10) NOT NULL;
START TRANSACTION;
INSERT INTO pod03_commit_demo_v2 (id, result) VALUES (1, 'PASS');
COMMIT;
SELECT result AS commit_result FROM pod03_commit_demo_v2 WHERE id = 1;
DROP TEMPORARY TABLE pod03_commit_demo_v2;
