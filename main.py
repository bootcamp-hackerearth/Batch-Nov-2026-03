"""End-to-end Medical Coding (ICD-10-CM / ICD-10-PCS / MS-DRG) CLI application.

Integrates all implemented modules under ``coding/`` with the 5 FY2025_Apr
test encounters and clinical notes specified in the POD 3 specification PDF
(with hardcoded candidate suggestions pending the ``coding/suggest`` engine).
Run with: ``python main.py``
"""

from __future__ import annotations

import argparse
from dataclasses import dataclass, field
from datetime import date, datetime, timedelta
from pathlib import Path
from types import SimpleNamespace
from typing import Optional

from config import (
    AUDIT_SAMPLE_PCT,
    CONFIDENCE_THRESHOLD,
    FISCAL_YEAR_START_MONTH,
    QUERY_DUE_HOURS,
    RANDOM_SEED,
)
from coding.audit.sample import (
    AuditEncounter,
    create_audit_from_drg_result,
    get_eligible_encounters,
    is_eligible_for_audit,
    select_audit_sample,
    select_monthly_audit_sample,
)
from coding.finalise.checks import check_checks
from coding.grouping.drg import (
    DRGGroupingError,
    DRGResult,
    group_final_codes,
)
from coding.reference.drg_loader import DRGCode, DRGSet, load_drg
from coding.reference.drg_table import get_fiscal_year
from coding.reference.load_code_sets import (
    Code,
    CodeSet,
    InvalidCodeDateError,
    load_icd10,
)
from coding.routing.batch import process_batch
from coding.routing.queries import Query

VALID_POA_VALUES = frozenset({"Y", "N", "U", "W"})


@dataclass
class ClinicalNote:
    """Clinical note record matching TDD Section 13 `note` table."""

    note_id: str
    enc_id: str
    author_role: str  # "physician", "nurse", or "other"
    text: str
    signed_at: str


@dataclass
class HardcodedSuggestion:
    """Hardcoded NLP candidate code suggestion (placeholder for coding/suggest)."""

    sugg_id: str
    enc_id: str
    code: str
    code_type: str  # "ICD-10-CM" or "ICD-10-PCS"
    confidence: float
    evidence_note_id: str
    evidence_sentence_no: int
    evidence_text: str
    seq: int
    poa: Optional[str] = None
    keywords: list[str] = field(default_factory=list)
    status: str = "pending"


@dataclass
class PatientEncounter:
    """Hardcoded encounter with metadata, clinical notes, and candidate codes."""

    enc_id: str
    patient_ref: str
    setting: str  # "inpatient" or "outpatient"
    admit_date: date
    discharge_date: date
    dos: date
    payer: str
    status: str
    notes: list[ClinicalNote]
    initial_drg_code: str
    expected_drg_spec: dict[str, object]
    suggestions: list[HardcodedSuggestion]
    queries: list[Query] = field(default_factory=list)
    drg_result: Optional[DRGResult] = None


def build_hardcoded_encounters() -> list[PatientEncounter]:
    """Return the 5 FY2025_Apr encounters and clinical notes from the spec PDF."""
    return [
        PatientEncounter(
            enc_id="a3f8c210-4b9e-4d1a-8f3c-102938475601",
            patient_ref="Patient/PAT-2025-1001",
            setting="inpatient",
            admit_date=date(2025, 5, 12),
            dos=date(2025, 5, 12),
            discharge_date=date(2025, 5, 15),
            payer="Medicare Part A",
            status="final",
            initial_drg_code="195",
            expected_drg_spec={
                "ms_drg": "322",
                "mdc": "05",
                "type": "SURG",
                "title": "PERCUTANEOUS CARDIOVASCULAR PROCEDURES WITH INTRALUMINAL DEVICE WITHOUT MCC",
                "relative_weight": 1.8092,
                "applicable": True,
            },
            notes=[
                ClinicalNote(
                    note_id="11a1b2c3-d4e5-4f60-8a7b-102938475611",
                    enc_id="a3f8c210-4b9e-4d1a-8f3c-102938475601",
                    author_role="physician",
                    signed_at="2025-05-15T14:20:00Z",
                    text=(
                        "DISCHARGE SUMMARY & CARDIAC CATHETERIZATION REPORT: Patient "
                        "presented with acute chest pain and anterior ST-segment elevations "
                        "on 12-lead ECG. Final principal diagnosis: ST elevation (STEMI) "
                        "myocardial infarction involving left anterior descending coronary "
                        "artery. Emergent coronary angiography demonstrated 99% thrombotic "
                        "occlusion of the proximal LAD. Procedure performed on 2025-05-12: "
                        "Dilation of coronary artery, one artery with drug-eluting "
                        "intraluminal device, percutaneous approach via right radial artery "
                        "access using a single everolimus drug-eluting stent. TIMI-3 flow "
                        "restored without cardiogenic shock, heart failure, or major "
                        "complications. Discharged stable on dual antiplatelet therapy."
                    ),
                ),
                ClinicalNote(
                    note_id="11a1b2c3-d4e5-4f60-8a7b-102938475612",
                    enc_id="a3f8c210-4b9e-4d1a-8f3c-102938475601",
                    author_role="nurse",
                    signed_at="2025-05-13T07:45:00Z",
                    text=(
                        "CCU NURSING PROGRESS NOTE: Post-op day 1 following percutaneous "
                        "coronary intervention for STEMI involving the left anterior "
                        "descending coronary artery. Right radial access site hemostatic "
                        "without hematoma. Telemetry shows normal sinus rhythm, no recurrent "
                        "angina, and patient tolerating cardiac diet."
                    ),
                ),
            ],
            suggestions=[
                HardcodedSuggestion(
                    sugg_id="SUGG-1001-CM",
                    enc_id="a3f8c210-4b9e-4d1a-8f3c-102938475601",
                    code="I2102",
                    code_type="ICD-10-CM",
                    confidence=0.95,
                    evidence_note_id="11a1b2c3-d4e5-4f60-8a7b-102938475611",
                    evidence_sentence_no=2,
                    evidence_text=(
                        "Final principal diagnosis: ST elevation (STEMI) myocardial "
                        "infarction involving left anterior descending coronary artery."
                    ),
                    seq=1,
                    poa="Y",
                    keywords=[
                        "ST elevation myocardial infarction",
                        "STEMI",
                        "left anterior descending coronary artery",
                    ],
                ),
                HardcodedSuggestion(
                    sugg_id="SUGG-1001-PCS",
                    enc_id="a3f8c210-4b9e-4d1a-8f3c-102938475601",
                    code="027034Z",
                    code_type="ICD-10-PCS",
                    confidence=0.92,
                    evidence_note_id="11a1b2c3-d4e5-4f60-8a7b-102938475611",
                    evidence_sentence_no=4,
                    evidence_text=(
                        "Procedure performed on 2025-05-12: Dilation of coronary artery, "
                        "one artery with drug-eluting intraluminal device, percutaneous "
                        "approach via right radial artery access using a single everolimus "
                        "drug-eluting stent."
                    ),
                    seq=2,
                    poa=None,
                    keywords=[
                        "dilation of coronary artery",
                        "one artery",
                        "drug-eluting intraluminal device",
                        "percutaneous approach",
                    ],
                ),
            ],
        ),
        PatientEncounter(
            enc_id="b7e49d20-8c31-4a6f-9e2b-203948576102",
            patient_ref="Patient/PAT-2025-1002",
            setting="inpatient",
            admit_date=date(2025, 6, 3),
            dos=date(2025, 6, 3),
            discharge_date=date(2025, 6, 5),
            payer="Blue Cross Blue Shield PPO",
            status="coded",
            initial_drg_code="399",
            expected_drg_spec={
                "ms_drg": "399",
                "mdc": "06",
                "type": "SURG",
                "title": "APPENDIX PROCEDURES WITHOUT CC/MCC",
                "relative_weight": 1.1238,
                "applicable": True,
            },
            notes=[
                ClinicalNote(
                    note_id="22b2c3d4-e5f6-4a71-9b8c-203948576221",
                    enc_id="b7e49d20-8c31-4a6f-9e2b-203948576102",
                    author_role="physician",
                    signed_at="2025-06-05T11:10:00Z",
                    text=(
                        "OPERATIVE AND DISCHARGE NOTE: Patient admitted with right lower "
                        "quadrant rebound tenderness and leukocytosis. Intraoperative "
                        "findings confirmed acute appendicitis with localized peritonitis, "
                        "without perforation or gangrene. Standard three-port laparoscopic "
                        "surgery was performed: resection of appendix, percutaneous "
                        "endoscopic approach. Mesoappendix and appendiceal base divided "
                        "cleanly; entire appendix removed intact. Uncomplicated "
                        "postoperative recovery with return of bowel function prior to "
                        "discharge."
                    ),
                ),
                ClinicalNote(
                    note_id="22b2c3d4-e5f6-4a71-9b8c-203948576222",
                    enc_id="b7e49d20-8c31-4a6f-9e2b-203948576102",
                    author_role="nurse",
                    signed_at="2025-06-04T08:00:00Z",
                    text=(
                        "SURGICAL UNIT NURSING NOTE: Patient ambulating independently on "
                        "postoperative day 1 after laparoscopic resection of appendix for "
                        "acute appendicitis with localized peritonitis. Three laparoscopic "
                        "port dressings clean, dry, and intact; afebrile and pain "
                        "controlled with oral analgesics."
                    ),
                ),
            ],
            suggestions=[
                HardcodedSuggestion(
                    sugg_id="SUGG-1002-CM",
                    enc_id="b7e49d20-8c31-4a6f-9e2b-203948576102",
                    code="K3530",
                    code_type="ICD-10-CM",
                    confidence=0.91,
                    evidence_note_id="22b2c3d4-e5f6-4a71-9b8c-203948576221",
                    evidence_sentence_no=2,
                    evidence_text=(
                        "Intraoperative findings confirmed acute appendicitis with "
                        "localized peritonitis, without perforation or gangrene."
                    ),
                    seq=1,
                    poa="Y",
                    keywords=[
                        "acute appendicitis",
                        "localized peritonitis",
                        "without perforation or gangrene",
                    ],
                ),
                HardcodedSuggestion(
                    sugg_id="SUGG-1002-PCS",
                    enc_id="b7e49d20-8c31-4a6f-9e2b-203948576102",
                    code="0DTJ4ZZ",
                    code_type="ICD-10-PCS",
                    confidence=0.90,
                    evidence_note_id="22b2c3d4-e5f6-4a71-9b8c-203948576221",
                    evidence_sentence_no=3,
                    evidence_text=(
                        "Standard three-port laparoscopic surgery was performed: "
                        "resection of appendix, percutaneous endoscopic approach."
                    ),
                    seq=2,
                    poa=None,
                    keywords=[
                        "resection of appendix",
                        "percutaneous endoscopic approach",
                    ],
                ),
            ],
        ),
        PatientEncounter(
            enc_id="c9d12a54-3f78-4c92-b5a1-304958671203",
            patient_ref="Patient/PAT-2025-1003",
            setting="inpatient",
            admit_date=date(2025, 7, 8),
            dos=date(2025, 7, 8),
            discharge_date=date(2025, 7, 11),
            payer="UnitedHealthcare Commercial",
            status="queried",
            initial_drg_code="399",
            expected_drg_spec={
                "ms_drg": "470",
                "mdc": "08",
                "type": "SURG",
                "title": "MAJOR HIP AND KNEE JOINT REPLACEMENT OR REATTACHMENT OF LOWER EXTREMITY WITHOUT MCC",
                "relative_weight": 1.8855,
                "applicable": True,
            },
            notes=[
                ClinicalNote(
                    note_id="33c3d4e5-f6a7-4b82-8c9d-304958671331",
                    enc_id="c9d12a54-3f78-4c92-b5a1-304958671203",
                    author_role="physician",
                    signed_at="2025-07-11T15:30:00Z",
                    text=(
                        "ORTHOPEDIC SURGERY OPERATIVE & DISCHARGE REPORT: Diagnosis: "
                        "Unilateral primary osteoarthritis, right knee, severe "
                        "tricompartmental degenerative joint disease refractory to "
                        "conservative therapy. Procedure performed on 2025-07-08: "
                        "Replacement of right knee joint with synthetic substitute, "
                        "cemented, open approach. Medial parapatellar arthrotomy "
                        "performed; femoral, tibial, and patellar components implanted "
                        "using polymethylmethacrylate bone cement. No intraoperative "
                        "complications."
                    ),
                ),
                ClinicalNote(
                    note_id="33c3d4e5-f6a7-4b82-8c9d-304958671332",
                    enc_id="c9d12a54-3f78-4c92-b5a1-304958671203",
                    author_role="other",
                    signed_at="2025-07-10T16:15:00Z",
                    text=(
                        "PHYSICAL THERAPY & CDI DOCUMENTATION NOTE: Patient completed "
                        "gait training 150 feet with rolling walker following open right "
                        "total knee arthroplasty for unilateral primary osteoarthritis of "
                        "the right knee. CDI query logged and resolved confirming cemented "
                        "fixation of synthetic substitute prosthesis; encounter held in "
                        "queried status pending final coding sign-off."
                    ),
                ),
            ],
            suggestions=[
                HardcodedSuggestion(
                    sugg_id="SUGG-1003-CM",
                    enc_id="c9d12a54-3f78-4c92-b5a1-304958671203",
                    code="M1711",
                    code_type="ICD-10-CM",
                    confidence=0.89,
                    evidence_note_id="33c3d4e5-f6a7-4b82-8c9d-304958671331",
                    evidence_sentence_no=1,
                    evidence_text=(
                        "Diagnosis: Unilateral primary osteoarthritis, right knee, severe "
                        "tricompartmental degenerative joint disease refractory to "
                        "conservative therapy."
                    ),
                    seq=1,
                    poa="Y",
                    keywords=["unilateral primary osteoarthritis", "right knee"],
                ),
                HardcodedSuggestion(
                    sugg_id="SUGG-1003-PCS",
                    enc_id="c9d12a54-3f78-4c92-b5a1-304958671203",
                    code="0SRC0J9",
                    code_type="ICD-10-PCS",
                    confidence=0.74,  # Matches CDI queried status in Note 2 (< 0.80)
                    evidence_note_id="33c3d4e5-f6a7-4b82-8c9d-304958671331",
                    evidence_sentence_no=2,
                    evidence_text=(
                        "Procedure performed on 2025-07-08: Replacement of right knee "
                        "joint with synthetic substitute, cemented, open approach."
                    ),
                    seq=2,
                    poa=None,
                    keywords=[
                        "replacement of right knee joint",
                        "synthetic substitute",
                        "cemented",
                        "open approach",
                    ],
                ),
            ],
        ),
        PatientEncounter(
            enc_id="d4e56b78-1a23-4f45-8c67-405968772304",
            patient_ref="Patient/PAT-2025-1004",
            setting="inpatient",
            admit_date=date(2025, 8, 18),
            dos=date(2025, 8, 18),
            discharge_date=date(2025, 8, 21),
            payer="Aetna Medicare Advantage",
            status="suggested",
            initial_drg_code="195",
            expected_drg_spec={
                "ms_drg": "033",
                "mdc": "01",
                "type": "SURG",
                "title": "VENTRICULAR SHUNT PROCEDURES WITHOUT CC/MCC",
                "relative_weight": 1.5955,
                "applicable": True,
            },
            notes=[
                ClinicalNote(
                    note_id="44d4e5f6-a7b8-4c93-9d0e-405968772441",
                    enc_id="d4e56b78-1a23-4f45-8c67-405968772304",
                    author_role="physician",
                    signed_at="2025-08-21T10:05:00Z",
                    text=(
                        "NEUROSURGERY OPERATIVE & DISCHARGE SUMMARY: Patient presented "
                        "with progressive headache, gait ataxia, and triventricular "
                        "enlargement on cranial MRI due to aqueductal stenosis. Principal "
                        "diagnosis: Obstructive hydrocephalus. Procedure performed on "
                        "2025-08-18: Bypass cerebral ventricle to peritoneal cavity with "
                        "synthetic substitute, open approach (right frontal "
                        "ventriculoperitoneal shunt placement using programmable silicone "
                        "shunt catheter and valve system). Postoperative head CT confirmed "
                        "decompressed ventricles and satisfactory catheter tip placement."
                    ),
                ),
                ClinicalNote(
                    note_id="44d4e5f6-a7b8-4c93-9d0e-405968772442",
                    enc_id="d4e56b78-1a23-4f45-8c67-405968772304",
                    author_role="nurse",
                    signed_at="2025-08-19T06:30:00Z",
                    text=(
                        "NEURO ICU NURSING NOTE: GCS 15, pupils equal and reactive to "
                        "light. Right frontal cranial incision and abdominal peritoneal "
                        "incision clean and intact following open ventriculoperitoneal "
                        "shunt bypass from cerebral ventricle to peritoneal cavity for "
                        "obstructive hydrocephalus."
                    ),
                ),
            ],
            suggestions=[
                HardcodedSuggestion(
                    sugg_id="SUGG-1004-CM",
                    enc_id="d4e56b78-1a23-4f45-8c67-405968772304",
                    code="G911",
                    code_type="ICD-10-CM",
                    confidence=0.88,
                    evidence_note_id="44d4e5f6-a7b8-4c93-9d0e-405968772441",
                    evidence_sentence_no=2,
                    evidence_text="Principal diagnosis: Obstructive hydrocephalus.",
                    seq=1,
                    poa="Y",
                    keywords=["obstructive hydrocephalus"],
                ),
                HardcodedSuggestion(
                    sugg_id="SUGG-1004-PCS",
                    enc_id="d4e56b78-1a23-4f45-8c67-405968772304",
                    code="00160J6",
                    code_type="ICD-10-PCS",
                    confidence=0.86,
                    evidence_note_id="44d4e5f6-a7b8-4c93-9d0e-405968772441",
                    evidence_sentence_no=3,
                    evidence_text=(
                        "Procedure performed on 2025-08-18: Bypass cerebral ventricle to "
                        "peritoneal cavity with synthetic substitute, open approach "
                        "(right frontal ventriculoperitoneal shunt placement using "
                        "programmable silicone shunt catheter and valve system)."
                    ),
                    seq=2,
                    poa=None,
                    keywords=[
                        "bypass cerebral ventricle to peritoneal cavity",
                        "synthetic substitute",
                        "open approach",
                    ],
                ),
            ],
        ),
        PatientEncounter(
            enc_id="e8f90c12-6d45-4b89-9a01-506978873405",
            patient_ref="Patient/PAT-2025-1005",
            setting="outpatient",
            admit_date=date(2025, 9, 9),
            dos=date(2025, 9, 9),
            discharge_date=date(2025, 9, 9),
            payer="Cigna Commercial",
            status="open",
            initial_drg_code="206",
            expected_drg_spec={
                "ms_drg": "206",
                "mdc": "04",
                "type": "MED",
                "title": "OTHER RESPIRATORY SYSTEM DIAGNOSES WITHOUT MCC",
                "relative_weight": 0.9058,
                "applicable": False,
                "note": (
                    "Outpatient setting (MS-DRG N/A in billing); 0BB38ZX "
                    "(transbronchial lung biopsy) is non-O.R., inpatient clinical "
                    "equivalent shown."
                ),
            },
            notes=[
                ClinicalNote(
                    note_id="55e5f6a7-b8c9-4d04-ae1f-506978873551",
                    enc_id="e8f90c12-6d45-4b89-9a01-506978873405",
                    author_role="physician",
                    signed_at="2025-09-09T13:40:00Z",
                    text=(
                        "OUTPATIENT BRONCHOSCOPY PROCEDURE NOTE: Indication: 1.4 cm "
                        "solitary pulmonary nodule identified on chest CT in the apical "
                        "segment of the right upper lobe. Procedure performed: Flexible "
                        "fiberoptic bronchoscopy with fluoroscopic-guided transbronchial "
                        "biopsy — excision of right upper lung lobe, via natural or "
                        "artificial opening endoscopic, diagnostic. Three tissue biopsy "
                        "specimens obtained and sent to surgical pathology. Post-procedure "
                        "chest radiograph negative for pneumothorax; patient discharged "
                        "home same day."
                    ),
                ),
                ClinicalNote(
                    note_id="55e5f6a7-b8c9-4d04-ae1f-506978873552",
                    enc_id="e8f90c12-6d45-4b89-9a01-506978873405",
                    author_role="other",
                    signed_at="2025-09-09T14:10:00Z",
                    text=(
                        "PULMONARY ENDOSCOPY & SPECIMEN CHAIN-OF-CUSTODY LOG: Diagnostic "
                        "endoscopic biopsy tissue from right upper lung lobe labeled and "
                        "accessioned for solitary pulmonary nodule workup. Patient "
                        "recovered in outpatient bronchoscopy suite and discharged in "
                        "stable condition."
                    ),
                ),
            ],
            suggestions=[
                HardcodedSuggestion(
                    sugg_id="SUGG-1005-CM",
                    enc_id="e8f90c12-6d45-4b89-9a01-506978873405",
                    code="R911",
                    code_type="ICD-10-CM",
                    confidence=0.90,
                    evidence_note_id="55e5f6a7-b8c9-4d04-ae1f-506978873551",
                    evidence_sentence_no=1,
                    evidence_text=(
                        "Indication: 1.4 cm solitary pulmonary nodule identified on "
                        "chest CT in the apical segment of the right upper lobe."
                    ),
                    seq=1,
                    poa=None,  # POA applies to inpatient diagnoses only (R-06)
                    keywords=["solitary pulmonary nodule"],
                ),
                HardcodedSuggestion(
                    sugg_id="SUGG-1005-PCS",
                    enc_id="e8f90c12-6d45-4b89-9a01-506978873405",
                    code="0BB38ZX",
                    code_type="ICD-10-PCS",
                    confidence=0.72,  # Below 0.80 -> triggers clinician query
                    evidence_note_id="55e5f6a7-b8c9-4d04-ae1f-506978873551",
                    evidence_sentence_no=2,
                    evidence_text=(
                        "Procedure performed: Flexible fiberoptic bronchoscopy with "
                        "fluoroscopic-guided transbronchial biopsy — excision of right "
                        "upper lung lobe, via natural or artificial opening endoscopic, "
                        "diagnostic."
                    ),
                    seq=2,
                    poa=None,
                    keywords=[
                        "excision of right upper lung lobe",
                        "via natural or artificial opening endoscopic",
                        "diagnostic",
                    ],
                ),
            ],
        ),
    ]


def select_code_set_for_dos(
    code_sets: dict[str, CodeSet],
    system: str,
    dos: date,
) -> CodeSet:
    """Find the CodeSet for the given system active on the date of service."""
    for code_set in code_sets.values():
        if code_set.system == system and code_set.is_valid_on(dos):
            return code_set
    raise InvalidCodeDateError(system, dos, dos, dos)


def find_related_code(
    code_set: CodeSet,
    code: str,
    fallback_map: dict[str, str],
) -> str:
    """Find an alternative code in the same family for clinician query options."""
    related = code_set.get_related_codes(code)
    for item in related:
        if item.is_billable():
            return item.code
    if related:
        return related[0].code
    normalized = code.strip().replace(".", "").upper()
    return fallback_map.get(normalized, f"{normalized}-ALT")


def validate_finalisation_rules(
    encounter: PatientEncounter,
    icd10_sets: dict[str, CodeSet],
) -> None:
    """Enforce F-05 / R-04 / R-05 / R-06 checks before encounter finalisation."""
    # R-04: no open queries and no pending/queried suggestions
    open_queries = [q for q in encounter.queries if q.status == "open"]
    if open_queries:
        raise ValueError(
            f"Encounter {encounter.enc_id} has {len(open_queries)} open query(ies)."
        )

    unresolved = [
        s for s in encounter.suggestions if s.status in ("pending", "queried")
    ]
    if unresolved:
        raise ValueError(
            f"Encounter {encounter.enc_id} has {len(unresolved)} unreviewed suggestion(s)."
        )

    # R-05: exactly one principal diagnosis (seq == 1)
    principal_dx = [
        s
        for s in encounter.suggestions
        if s.code_type == "ICD-10-CM" and s.seq == 1 and s.status == "accepted"
    ]
    if len(principal_dx) != 1:
        raise ValueError(
            f"Encounter {encounter.enc_id} must have exactly 1 principal diagnosis, "
            f"found {len(principal_dx)}."
        )

    # R-06 & F-01: POA required for inpatient diagnoses + billable & DOS-valid code check
    for sugg in encounter.suggestions:
        if sugg.status != "accepted":
            continue
        if encounter.setting == "inpatient" and sugg.code_type == "ICD-10-CM":
            if sugg.poa not in VALID_POA_VALUES:
                raise ValueError(
                    f"Missing or invalid POA {sugg.poa!r} for inpatient diagnosis {sugg.code}."
                )
        code_set = select_code_set_for_dos(icd10_sets, sugg.code_type, encounter.dos)
        code_set.validate_on(encounter.dos)
        code_obj = code_set.get_code(sugg.code)
        if code_obj is None or not code_obj.is_billable():
            raise ValueError(
                f"Code {sugg.code} is missing or non-billable in {code_set.code_set_id}."
            )


def prompt_query_answer(query: Query, encounter: PatientEncounter) -> str:
    """Prompt the user interactively to answer a clinician query."""
    print(f"\n  [Interactive Query] {encounter.enc_id} ({encounter.patient_ref})")
    print(f"  Question: {query.question}")
    for idx, option in enumerate(query.options, start=1):
        print(f"    {idx}. {option}")

    while True:
        choice = input("  Select option number: ").strip()
        if choice.isdigit() and 1 <= int(choice) <= len(query.options):
            return query.options[int(choice) - 1]
        print("  Invalid choice, please enter a valid option number.")


def print_banner(title: str) -> None:
    """Print a section header for CLI readability."""
    print("\n" + "=" * 78)
    print(title)
    print("=" * 78)


def run_pipeline(
    data_dir: Path,
    encounter_filter: Optional[str] = None,
    interactive: bool = False,
    audit_pct: float = float(AUDIT_SAMPLE_PCT),
    seed: int = RANDOM_SEED,
) -> None:
    """Execute the end-to-end medical coding CLI workflow."""
    print_banner("MEDICAL CODING WORKFLOW CLI (ICD-10-CM / ICD-10-PCS / MS-DRG)")
    print(
        f"Config -> CONFIDENCE_THRESHOLD={CONFIDENCE_THRESHOLD}, "
        f"QUERY_DUE_HOURS={QUERY_DUE_HOURS}, "
        f"FISCAL_YEAR_START_MONTH={FISCAL_YEAR_START_MONTH}, "
        f"AUDIT_SAMPLE_PCT={audit_pct}%, RANDOM_SEED={seed}"
    )

    # 1. Load reference code sets (F-01)
    print_banner("1. Loading Reference Code Sets (F-01, R-01)")
    icd10_sets = load_icd10(data_dir)
    drg_sets = load_drg(data_dir)

    if not icd10_sets:
        raise RuntimeError(f"No ICD-10 order files found under {data_dir}")
    if not drg_sets:
        raise RuntimeError(f"No MS-DRG files found under {data_dir}")

    for cs_id, cs in icd10_sets.items():
        print(
            f"  Loaded {cs_id:<20} | {cs.system:<10} | {cs.version:<10} | "
            f"{cs.effective_from}..{cs.effective_to} | {len(cs._codes):,} codes"
        )
    for drg_id, ds in drg_sets.items():
        print(
            f"  Loaded {drg_id:<20} | MS-DRG     | {ds.version:<10} | "
            f"{ds.effective_from}..{ds.effective_to} | {len(ds._codes):,} DRGs"
        )

    # 2. Load hardcoded encounters (F-02 placeholder)
    encounters = build_hardcoded_encounters()
    if encounter_filter:
        encounters = [
            e
            for e in encounters
            if encounter_filter in (e.enc_id, e.patient_ref)
        ]
        if not encounters:
            raise ValueError(f"Unknown encounter ID / patient_ref: {encounter_filter}")

    fallback_related = {
        "0SRC0J9": "0SRC0JZ",
        "0BB38ZX": "0BB34ZX",
    }

    audit_records: list[AuditEncounter] = []

    def weight_lookup(drg_code: str, dos: date) -> Optional[float]:
        drg_obj: Optional[DRGCode] = DRGSet.lookup_by_dos(drg_sets, drg_code, dos)
        return drg_obj.Weight if drg_obj is not None else None

    for idx, encounter in enumerate(encounters, start=1):
        print_banner(
            f"Encounter {idx}: {encounter.patient_ref} | enc_id={encounter.enc_id}"
        )
        fy = get_fiscal_year(encounter.discharge_date)
        print(
            f"Setting: {encounter.setting} | Payer: {encounter.payer} | "
            f"Initial status: {encounter.status}"
        )
        print(
            f"Admit: {encounter.admit_date} | DOS: {encounter.dos} | "
            f"Discharge: {encounter.discharge_date} (FY{fy})"
        )
        print("Clinical Notes:")
        for note in encounter.notes:
            preview = note.text if len(note.text) <= 130 else note.text[:127] + "..."
            print(
                f"  - Note {note.note_id} ({note.author_role}, {note.signed_at}): {preview}"
            )

        # 3. Validate candidate suggestions against DOS-active CodeSet & evidence (F-01, F-02, R-07)
        print("\n[Step A] Reference Validation & Evidence Traceability (F-01, F-02, R-07):")
        related_codes: dict[str, str] = {}
        batch_payload: list[dict] = []

        for sugg in encounter.suggestions:
            if not sugg.evidence_text.strip() or sugg.evidence_sentence_no < 1:
                raise ValueError(
                    f"Suggestion {sugg.sugg_id} violates R-07 (missing evidence)."
                )
            code_set = select_code_set_for_dos(icd10_sets, sugg.code_type, encounter.dos)
            code_set.validate_on(encounter.dos)
            ref_code: Optional[Code] = code_set.get_code(sugg.code)
            if ref_code is None or not ref_code.is_billable():
                raise ValueError(
                    f"Code {sugg.code} is invalid or non-billable in {code_set.code_set_id}"
                )

            related_codes[sugg.code] = find_related_code(
                code_set, sugg.code, fallback_related
            )
            batch_payload.append(
                {
                    "sugg_id": sugg.sugg_id,
                    "enc_id": encounter.enc_id,
                    "code": sugg.code,
                    "confidence": sugg.confidence,
                }
            )
            print(
                f"  - {sugg.code_type:<10} {ref_code.code:<8} | billable={ref_code.is_billable()} | "
                f"conf={sugg.confidence:.2f} | seq={sugg.seq} | poa={sugg.poa or '-'} | "
                f"note={sugg.evidence_note_id[:8]}..[S{sugg.evidence_sentence_no}]"
            )
            print(f"    Description: {ref_code.description}")
            print(f"    Keywords   : {', '.join(sugg.keywords)}")

        encounter.status = "suggested"

        # 4. Confidence Routing & Clinician Queries (F-03, F-04, R-02, R-03)
        print("\n[Step B] Confidence Routing & Clinician Queries (F-03, F-04, R-02):")
        routed_results = list(process_batch(batch_payload, related_codes))
        for sugg, (routed_item, query) in zip(encounter.suggestions, routed_results):
            sugg.status = routed_item["status"]
            print(
                f"  - {sugg.code:<8} (conf={sugg.confidence:.2f}) -> status={sugg.status}"
            )
            if query is not None:
                encounter.status = "queried"
                encounter.queries.append(query)
                print(
                    f"    Query {query.query_id[:8]}... created (status={query.status}, "
                    f"due={query.due_at:%Y-%m-%d %H:%M}, options={query.options})"
                )
                chosen = (
                    prompt_query_answer(query, encounter)
                    if interactive
                    else query.options[0]
                )
                query.answer(chosen)
                query.close()
                print(
                    f"    Clinician answered '{chosen}' -> query status={query.status}"
                )

        for sugg in encounter.suggestions:
            sugg.status = "accepted"
        encounter.status = "coded"
        print(f"  Coder review complete -> encounter status={encounter.status}")

        # 5. Finalisation Checks (F-05, R-04, R-05, R-06)
        print("\n[Step C] Finalisation Checks (F-05, R-04..R-06):")
        print(f"  Finalise module check: {check_checks()}")
        validate_finalisation_rules(encounter, icd10_sets)
        encounter.status = "final"
        print(f"  All finalisation rules passed -> encounter status={encounter.status}")

        # 6. MS-DRG Grouping (F-06)
        print("\n[Step D] MS-DRG Grouping (F-06):")
        final_codes = [
            SimpleNamespace(
                encounter_id=encounter.enc_id,
                code=s.code,
                code_type=s.code_type,
                seq=s.seq,
                poa=s.poa,
            )
            for s in encounter.suggestions
            if s.status == "accepted"
        ]
        try:
            drg_result = group_final_codes(
                enc_id=encounter.enc_id,
                status=encounter.status,
                discharge_date=encounter.discharge_date,
                patient_type=encounter.setting,
                final_codes=final_codes,
            )
        except DRGGroupingError as exc:
            print(f"  MS-DRG Grouping skipped/rejected: {exc}")
            spec_note = encounter.expected_drg_spec.get("note")
            if spec_note:
                print(
                    f"  Spec Reference (applicable={encounter.expected_drg_spec['applicable']}): "
                    f"MS-DRG {encounter.expected_drg_spec['ms_drg']} — {spec_note}"
                )
            continue

        encounter.drg_result = drg_result
        encounter.status = "grouped"

        drg_info = DRGSet.lookup_by_dos(
            drg_sets, drg_result.drg_code, encounter.discharge_date
        )
        drg_desc = drg_info.description if drg_info else "Unknown"
        drg_weight = drg_info.Weight if drg_info else None
        drg_mdc = drg_info.MDC if drg_info else "-"
        drg_type = drg_info.Type if drg_info else "-"
        print(
            f"  Grouped DRG: {drg_result.drg_code} ({drg_result.drg_version}) | "
            f"MDC={drg_mdc} | Type={drg_type} | Table5 Weight={drg_weight} | "
            f"Spec Weight={encounter.expected_drg_spec['relative_weight']}"
        )
        print(f"  Title: {drg_desc}")
        print(f"  Encounter status={encounter.status}")

        audit_rec = create_audit_from_drg_result(
            initial_drg_code=encounter.initial_drg_code,
            final_drg_result=drg_result,
            discharge_date=encounter.discharge_date,
            finalised_date=encounter.discharge_date + timedelta(days=1),
            weight_lookup=weight_lookup,
        )
        audit_records.append(audit_rec)

    # 7. Query Escalation Demo (R-03, T-04)
    print_banner("2. Clinician Query Escalation Check (F-04, R-03, T-04)")
    overdue_query = Query(
        enc_id="c9d12a54-3f78-4c92-b5a1-304958671203",
        question="Confirm cemented fixation of synthetic knee prosthesis.",
        options=["0SRC0J9", "0SRC0JZ"],
    )
    overdue_query.due_at = datetime.now() - timedelta(hours=1)
    escalated = overdue_query.escalate()
    print(f"  Overdue query escalated={escalated}, status={overdue_query.status}")

    # 8. Upcoding Audit Sampling (F-07, R-08)
    print_banner("3. Upcoding Audit Summary & Sampling (F-07, R-08)")
    if not audit_records:
        print("  No inpatient grouped encounters available for upcoding audit.")
        return

    for rec in audit_records:
        eligible = is_eligible_for_audit(rec.initial_weight, rec.final_weight)
        print(
            f"  {rec.enc_id}: initial_weight={rec.initial_weight:.4f} -> "
            f"final_weight={rec.final_weight:.4f} | eligible={eligible}"
        )

    eligible_list = get_eligible_encounters(audit_records)
    print(
        f"\n  Inpatient cohort eligible for upcoding audit: "
        f"{len(eligible_list)}/{len(audit_records)}"
    )
    selected_cohort = select_audit_sample(
        audit_records, sample_pct=audit_pct, seed=seed
    )
    print(
        f"  Selected from current cohort (sample_pct={audit_pct}%, seed={seed}): "
        f"{selected_cohort}"
    )

    if len(eligible_list) > 0 and not selected_cohort:
        monthly_demo = [
            AuditEncounter(
                enc_id=f"PAT-2025-M{i:02d}",
                initial_weight=audit_records[0].initial_weight,
                final_weight=audit_records[0].final_weight,
                finalised_date=date(2025, 5, 20),
            )
            for i in range(1, 11)
        ]
        selected_monthly = select_monthly_audit_sample(
            monthly_demo,
            year=2025,
            month=5,
            sample_pct=audit_pct,
            seed=seed,
        )
        print(
            f"  10-encounter May 2025 monthly audit sample ({audit_pct}%, seed={seed}): "
            f"{selected_monthly}"
        )


def parse_args() -> argparse.Namespace:
    """Parse optional CLI arguments."""
    parser = argparse.ArgumentParser(
        description="Run the integrated Medical Coding (ICD-10 / MS-DRG) CLI workflow."
    )
    parser.add_argument(
        "--data-dir",
        type=Path,
        default=Path("data"),
        help="Path to reference data directory (default: data).",
    )
    parser.add_argument(
        "--encounter",
        type=str,
        default=None,
        help="Optional encounter UUID or patient_ref (e.g., Patient/PAT-2025-1001).",
    )
    parser.add_argument(
        "--interactive",
        action="store_true",
        help="Prompt interactively to answer clinician queries.",
    )
    parser.add_argument(
        "--audit-pct",
        type=float,
        default=float(AUDIT_SAMPLE_PCT),
        help=f"Upcoding audit sample percentage (default: {AUDIT_SAMPLE_PCT}).",
    )
    parser.add_argument(
        "--seed",
        type=int,
        default=RANDOM_SEED,
        help=f"Random seed for reproducible audit sampling (default: {RANDOM_SEED}).",
    )
    return parser.parse_args()


def main() -> None:
    args = parse_args()
    run_pipeline(
        data_dir=args.data_dir,
        encounter_filter=args.encounter,
        interactive=args.interactive,
        audit_pct=args.audit_pct,
        seed=args.seed,
    )


if __name__ == "__main__":
    main()
