# Medical Coding (HC-CP-03)

A Python medical coding platform (ICD-10-CM, ICD-10-PCS, and MS-DRG) providing both a **CLI pipeline** and a **Flask REST API** backed by **SQLAlchemy**, **Flask-Migrate**, and **MySQL**.

The API layer reuses the core domain modules under `coding/` (`reference`, `suggest`, `routing`, `finalise`, `grouping`, and `audit`) with no duplicated business logic, while preserving the standalone CLI workflow.

---

## Prerequisites

- Python 3.10 or later
- `pip`
- Git
- MySQL 8.0+ (required for running the Flask API and migrations)
- Postman (optional, for interactive API testing using `postman_collection.json`)

---

## Setup

### 1. Clone & Create Virtual Environment

```bash
git clone https://github.com/bootcamp-hackerearth/Batch-Nov-2026-03.git
cd Batch-Nov-2026-03
```

**macOS / Linux:**

```bash
python3 -m venv venv
source venv/bin/activate
```

**Windows (PowerShell):**

```powershell
python -m venv venv
.\venv\Scripts\Activate.ps1
```

### 2. Install Dependencies

```bash
pip install -r requirements.txt
```

### 3. Configure MySQL & Environment Variables

Create the MySQL database:

```sql
CREATE DATABASE IF NOT EXISTS medical_coding;
```

Create or update `.env` in the project root with your MySQL credentials:

```env
DATABASE_URL=mysql+pymysql://<mysql_user>:<mysql_password>@localhost:3306/medical_coding
```

### 4. Apply Database Migrations (Flask-Migrate)

Run Alembic migrations to create/update all tables, columns, and foreign keys:

```powershell
# Windows
.\venv\Scripts\flask.exe --app coding.api.run db upgrade

# macOS / Linux
flask --app coding.api.run db upgrade
```

### 5. Import ICD-10 and MS-DRG Reference Code Sets

Load the reference `.txt` files from `data/` (`icd10cm`, `icd10pcs`, and `ms-drg`) into MySQL:

```bash
# Import both ICD-10-CM/PCS and MS-DRG Table 5 files
python -m coding.api.import_code_sets

# Optional targeted imports
python -m coding.api.import_code_sets --icd-only
python -m coding.api.import_code_sets --drg-only
```

---

## Running the Application

### Option A: Flask REST API

Start the Flask server (verifies MySQL connectivity on startup):

```bash
python -m coding.api.run
```

The API listens on `http://127.0.0.1:5000`.

### Option B: CLI Workflow

Run the end-to-end CLI pipeline:

```bash
python main.py
```

View all supported CLI arguments with `python main.py --help`:

| Argument | Description |
|---|---|
| `-h`, `--help` | Display command-line help and exit. |
| `--data-dir DATA_DIR` | Path to reference data directory (default: `data`). |
| `--encounter ENCOUNTER` | Optional encounter UUID or `patient_ref` (e.g., `Patient/PAT-2025-1001`). |
| `--interactive` | Prompt interactively to answer clinician queries. |
| `--audit-pct AUDIT_PCT` | Upcoding audit sample percentage (default: `10`). |
| `--seed SEED` | Random seed for reproducible audit sampling (default: `42`). |

---

## Project Structure

```text
├── coding/
│   ├── api/
│   │   ├── models/          # SQLAlchemy models, relationships & foreign keys
│   │   ├── routes/          # Flask blueprints (encounters, codes, suggestions, queries, worklist, drg, audit)
│   │   ├── services/        # Service layer reusing core CLI modules
│   │   ├── __init__.py      # create_app() factory
│   │   ├── config.py        # Flask / SQLAlchemy configuration
│   │   ├── extensions.py    # db & migrate instances
│   │   ├── import_code_sets.py
│   │   └── run.py           # Flask server entrypoint
│   ├── audit/               # Upcoding audit eligibility & seeded random sampling
│   ├── finalise/            # Pre-finalisation validation rules (F-05, R-04..R-06)
│   ├── grouping/            # MS-DRG grouping engine & rules
│   ├── reference/           # ICD-10-CM/PCS & MS-DRG Table 5 loaders
│   ├── routing/             # Confidence routing (>=0.80 pending / <0.80 queried) & Query lifecycle
│   ├── suggest/             # sentences.py, rules.py, classifier.py, evidence.py
│   └── tests/               # Unit, integration, migration, and Flask API pytest suites
├── data/                    # ICD-10-CM, ICD-10-PCS, and MS-DRG Table 5 text files
├── migrations/              # Flask-Migrate / Alembic revision scripts
├── config.py                # Shared workflow constants (thresholds, SLA, seed)
├── main.py                  # Standalone CLI entrypoint
├── postman_collection.json  # End-to-end Postman v2.1.0 collection
└── requirements.txt
```

---

## End-to-End API Workflow & Endpoints

All endpoints operate on the same `enc_id` and persist state in MySQL:

```text
Create Encounter (open)
  -> Add Clinical Note(s)
  -> Validate Codes by DOS (optional standalone check)
  -> Generate & Route Suggestions (sentences -> rules -> classifier -> evidence -> routing)
       • confidence >= 0.80 -> suggestion: pending
       • confidence <  0.80 -> suggestion: queried + auto-created open query (48h due)
  -> Clinician Responds to Queries (answered -> unlocks linked suggestion to pending)
  -> Coder Accepts / Rejects Suggestions (all decided -> encounter: coded)
  -> Finalise Encounter (validates queries, suggestions, DOS/billability, 1 principal dx at seq=1, inpatient POA -> encounter: final)
  -> MS-DRG Grouping (finalised inpatient encounters -> drg_result + Table 5 weights)
  -> Upcoding Audit Eligibility & Seeded Random Sampling (final_weight > initial_weight -> audit_sample)
```

### API Reference

| Area | Method | Endpoint | Purpose |
|---|---|---|---|
| **Encounters** | `POST` | `/api/v1/encounters` | Create an encounter (supports optional inline `notes`); `422` if `inpatient` without `discharge_date`. |
| | `GET` | `/api/v1/encounters` | List encounters (filters: `?status=`, `?setting=`, `?patient_ref=`). |
| | `GET` | `/api/v1/encounters/<enc_id>` | Retrieve full encounter details with notes, suggestions, queries, final codes, and DRG result. |
| **Clinical Notes** | `POST` | `/api/v1/encounters/<enc_id>/notes` | Add a clinical note (`author_role`: `physician`, `nurse`, or `other`). |
| | `GET` | `/api/v1/encounters/<enc_id>/notes` | Retrieve all clinical notes for an encounter. |
| **Code Validation** | `POST` | `/api/v1/codes/validate` | Validate single or batch ICD-10-CM / ICD-10-PCS codes against DOS (accepts `dos` or `enc_id`). |
| | `GET` | `/api/v1/code-sets` | List imported code sets (filters: `?dos=YYYY-MM-DD`, `?system=`). |
| **Suggestions & Routing** | `POST` | `/api/v1/encounters/<enc_id>/suggest` | Run NLP/rule pipeline & confidence routing (`>= 0.80` -> `pending`; `< 0.80` -> `queried` + auto query). |
| | `GET` | `/api/v1/encounters/<enc_id>/suggestions` | Retrieve suggestions for an encounter (filter: `?status=`). |
| | `POST` | `/api/v1/suggestions/<sugg_id>/decision` | Accept or reject a `pending` suggestion (`{decision, coder_id}`). |
| **Worklist** | `GET` | `/api/v1/worklist?status=pending` | Coder worklist with suggestion counts and open query counts per encounter. |
| **Clinician Queries** | `POST` | `/api/v1/encounters/<enc_id>/queries` | Create a manual clinician query (`>= 2` options required; 48h SLA). |
| | `GET` | `/api/v1/encounters/<enc_id>/queries` | Retrieve queries for an encounter (filter: `?status=`). |
| | `GET` | `/api/v1/queries/<query_id>` | Retrieve a single query by ID. |
| | `POST` | `/api/v1/queries/<query_id>/response` | Submit clinician response (`{response, clinician_id}` -> `status: answered`, unlocks linked suggestion). |
| | `POST` | `/api/v1/queries/<query_id>/close` | Explicitly close an `answered` or `escalated` query. |
| **Finalisation** | `POST` | `/api/v1/encounters/<enc_id>/finalise` | Validate all rules and persist `final_code` rows (`status: final`). |
| | `GET` | `/api/v1/encounters/<enc_id>/final-codes` | Retrieve finalised codes for an encounter. |
| **MS-DRG Grouping** | `GET` | `/api/v1/drg/reference` | Search imported MS-DRG Table 5 codes (`?code=`, `?dos=`, `?mdc=`, `?type=`). |
| | `POST` | `/api/v1/encounters/<enc_id>/drg` | Group a finalised inpatient encounter into an MS-DRG and persist `drg_result`. |
| | `GET` | `/api/v1/encounters/<enc_id>/drg` | Retrieve the persisted MS-DRG result and Table 5 details. |
| **Audit Sampling** | `GET` / `POST` | `/api/v1/encounters/<enc_id>/audit` | Evaluate upcoding audit eligibility (`final_weight > initial_weight`) for an encounter. |
| | `GET` | `/api/v1/audit/eligible` | List all eligible grouped encounters (optional `?year=&month=`). |
| | `POST` | `/api/v1/audit/sample` | Run reproducible seeded random sampling (`{sample_pct, seed, year, month, persist}`). |
| | `GET` | `/api/v1/audit/samples` | Retrieve persisted audit sample history (`?year=&month=&enc_id=`). |

---

## Database Schema (MySQL)

Managed via SQLAlchemy models and Flask-Migrate (`migrations/versions/`):

- `code_set` — Versioned ICD-10-CM, ICD-10-PCS, and DRG code sets with effective date bounds.
- `code` — Individual codes (`code_set_id`, `code` composite PK), descriptions, and billable flags.
- `drg_reference` — MS-DRG Table 5 reference records (`mdc`, `drg_type`, relative `weight`) linked to `code_set`.
- `encounter` — Inpatient/outpatient encounters (`status`: `open`, `suggested`, `queried`, `coded`, `final`).
- `note` — Clinical notes linked to `encounter`.
- `suggestion` — Generated candidate codes with `confidence`, evidence traceability (`evidence_note_id`, `evidence_sentence_no`, `evidence_text`), routing `status`, `coder_id`, and `decided_at`.
- `query` — Clinician queries linked to `encounter` (and optionally `suggestion.sugg_id`) with JSON `options`, `response`, `clinician_id`, `created_at`, and `due_at`.
- `final_code` — Final claim-ready sequenced codes (`enc_id`, `seq` composite PK), `code_set_id`, `poa`, and `is_principal`.
- `drg_result` — MS-DRG grouping output (`drg_code`, `drg_version`, `grouped_at`) plus optional audit weight fields.
- `audit_sample` — Persisted upcoding audit sample selections linked to `encounter`.

---

## Testing

### Automated Tests (`pytest`)

```bash
# Run Flask API, workflow, and Alembic migration tests
pytest coding/tests/test_api.py -v

# Run all API and unit tests (fast suite)
pytest coding/tests --ignore=coding/tests/test_integration.py -v

# Run full CLI end-to-end integration tests
pytest coding/tests/test_integration.py -v
```

### Postman Testing

1. Ensure migrations are applied (`flask --app coding.api.run db upgrade`), reference data is imported (`python -m coding.api.import_code_sets`), and Flask is running (`python -m coding.api.run`).
2. In Postman, click **Import** -> **files** -> select `postman_collection.json`.
3. Execute requests **1 through 12b** in order — collection test scripts automatically capture and pass `enc_id`, `note_id`, `sugg_id_dx`, `sugg_id_px`, `sugg_id_queried`, and `query_id` across the workflow.

---

## Key Design Decisions

- **Suggestion method:** Rule-based matching (`sentences.py` -> `rules.py` -> `classifier.py` -> `evidence.py`) is used for this sprint. Future sprints may adopt a hybrid rules and text-model approach.
- **Confidence threshold:** Suggestions with confidence `>= 0.80` route to `pending`; `< 0.80` route to `queried` and automatically create an `open` clinician query with a 48-hour SLA (`QUERY_DUE_HOURS = 48`).
- **Finalisation rules:** Enforces no open/escalated queries, no pending/queried suggestions, DOS-active billable codes, strictly one principal diagnosis (`ICD-10-CM`) at `seq = 1`, valid POA (`Y`, `N`, `U`, `W`) for inpatient diagnoses, and `null` POA for procedures.
- **MS-DRG grouping & audit:** Applicable only to finalised inpatient encounters; audit eligibility triggers when `final_weight > initial_weight`, sampled reproducibly with `AUDIT_SAMPLE_PCT = 10` and `RANDOM_SEED = 42`.
- **Licensed codes:** CPT is omitted because its licensed code set is not provided.
