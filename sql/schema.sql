-- HC-CP-03 Medical Coding (Sprint 2) MySQL 8.4+ / 9.0 Schema
-- Matches TDD Section 13 (Complete Entity Specification)

CREATE DATABASE IF NOT EXISTS medical_coding
  CHARACTER SET utf8mb4
  COLLATE utf8mb4_unicode_ci;

USE medical_coding;

CREATE TABLE IF NOT EXISTS code_set (
  code_set_id VARCHAR(32) NOT NULL,
  `system` VARCHAR(16) NOT NULL,
  version VARCHAR(32) NOT NULL,
  effective_from DATE NOT NULL,
  effective_to DATE NOT NULL,
  PRIMARY KEY (code_set_id),
  CONSTRAINT chk_code_set_system CHECK (`system` IN ('ICD10CM', 'ICD10PCS', 'DRG')),
  CONSTRAINT chk_code_set_dates CHECK (effective_from <= effective_to)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;

CREATE TABLE IF NOT EXISTS code (
  code_set_id VARCHAR(32) NOT NULL,
  code VARCHAR(16) NOT NULL,
  description VARCHAR(512) NOT NULL,
  billable BOOLEAN NOT NULL,
  PRIMARY KEY (code_set_id, code),
  INDEX idx_code_value (code),
  CONSTRAINT fk_code_code_set
    FOREIGN KEY (code_set_id) REFERENCES code_set(code_set_id)
    ON DELETE CASCADE
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;

CREATE TABLE IF NOT EXISTS encounter (
  enc_id CHAR(36) NOT NULL,
  patient_ref VARCHAR(128) NOT NULL,
  setting VARCHAR(16) NOT NULL,
  admit_date DATE NULL,
  discharge_date DATE NULL,
  dos DATE NOT NULL,
  payer VARCHAR(128) NOT NULL,
  status VARCHAR(16) NOT NULL DEFAULT 'open',
  PRIMARY KEY (enc_id),
  INDEX idx_encounter_patient_ref (patient_ref),
  INDEX idx_encounter_dos (dos),
  INDEX idx_encounter_status (status),
  CONSTRAINT chk_encounter_setting CHECK (setting IN ('inpatient', 'outpatient')),
  CONSTRAINT chk_encounter_status CHECK (status IN ('open', 'suggested', 'queried', 'coded', 'final', 'grouped'))
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;

CREATE TABLE IF NOT EXISTS note (
  note_id CHAR(36) NOT NULL,
  enc_id CHAR(36) NOT NULL,
  author_role VARCHAR(16) NOT NULL,
  text MEDIUMTEXT NOT NULL,
  signed_at DATETIME NOT NULL,
  PRIMARY KEY (note_id),
  INDEX idx_note_enc_id (enc_id),
  CONSTRAINT chk_note_author_role CHECK (author_role IN ('physician', 'nurse', 'other')),
  CONSTRAINT fk_note_encounter
    FOREIGN KEY (enc_id) REFERENCES encounter(enc_id)
    ON DELETE CASCADE
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;

CREATE TABLE IF NOT EXISTS suggestion (
  sugg_id CHAR(36) NOT NULL,
  enc_id CHAR(36) NOT NULL,
  code VARCHAR(16) NOT NULL,
  code_set_id VARCHAR(32) NOT NULL,
  type VARCHAR(4) NOT NULL,
  confidence DECIMAL(4,3) NOT NULL,
  evidence_note_id CHAR(36) NOT NULL,
  evidence_sentence_no INT NOT NULL,
  evidence_text TEXT NOT NULL,
  status VARCHAR(16) NOT NULL DEFAULT 'pending',
  PRIMARY KEY (sugg_id),
  INDEX idx_suggestion_enc_id (enc_id),
  INDEX idx_suggestion_code_set (code_set_id, code),
  INDEX idx_suggestion_evidence_note (evidence_note_id),
  INDEX idx_suggestion_status (status),
  CONSTRAINT chk_suggestion_type CHECK (type IN ('dx', 'px')),
  CONSTRAINT chk_suggestion_confidence CHECK (confidence >= 0.000 AND confidence <= 1.000),
  CONSTRAINT chk_suggestion_sentence_no CHECK (evidence_sentence_no >= 1),
  CONSTRAINT chk_suggestion_status CHECK (status IN ('pending', 'accepted', 'rejected', 'queried')),
  CONSTRAINT fk_suggestion_encounter
    FOREIGN KEY (enc_id) REFERENCES encounter(enc_id)
    ON DELETE CASCADE,
  CONSTRAINT fk_suggestion_code_set
    FOREIGN KEY (code_set_id) REFERENCES code_set(code_set_id),
  CONSTRAINT fk_suggestion_code
    FOREIGN KEY (code_set_id, code) REFERENCES code(code_set_id, code),
  CONSTRAINT fk_suggestion_note
    FOREIGN KEY (evidence_note_id) REFERENCES note(note_id)
    ON DELETE CASCADE
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;

CREATE TABLE IF NOT EXISTS query (
  query_id CHAR(36) NOT NULL,
  enc_id CHAR(36) NOT NULL,
  question TEXT NOT NULL,
  options JSON NOT NULL,
  response TEXT NULL,
  status VARCHAR(16) NOT NULL DEFAULT 'open',
  created_at DATETIME NOT NULL,
  due_at DATETIME NOT NULL,
  PRIMARY KEY (query_id),
  INDEX idx_query_enc_id (enc_id),
  INDEX idx_query_status (status),
  INDEX idx_query_due_at (due_at),
  CONSTRAINT chk_query_status CHECK (status IN ('open', 'answered', 'escalated', 'closed')),
  CONSTRAINT fk_query_encounter
    FOREIGN KEY (enc_id) REFERENCES encounter(enc_id)
    ON DELETE CASCADE
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;

CREATE TABLE IF NOT EXISTS final_code (
  enc_id CHAR(36) NOT NULL,
  seq INT NOT NULL,
  code VARCHAR(16) NOT NULL,
  type VARCHAR(4) NOT NULL,
  poa CHAR(1) NULL,
  PRIMARY KEY (enc_id, seq),
  CONSTRAINT chk_final_code_seq CHECK (seq >= 1),
  CONSTRAINT chk_final_code_type CHECK (type IN ('dx', 'px')),
  CONSTRAINT chk_final_code_poa CHECK (poa IN ('Y', 'N', 'U', 'W') OR poa IS NULL),
  CONSTRAINT fk_final_code_encounter
    FOREIGN KEY (enc_id) REFERENCES encounter(enc_id)
    ON DELETE CASCADE
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;

CREATE TABLE IF NOT EXISTS drg_result (
  enc_id CHAR(36) NOT NULL,
  drg_code VARCHAR(8) NOT NULL,
  drg_version VARCHAR(32) NOT NULL,
  grouped_at DATETIME NOT NULL,
  PRIMARY KEY (enc_id),
  CONSTRAINT fk_drg_result_encounter
    FOREIGN KEY (enc_id) REFERENCES encounter(enc_id)
    ON DELETE CASCADE
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;

