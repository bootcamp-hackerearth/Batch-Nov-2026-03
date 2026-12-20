# Medical Coding (HC-CP-03)

**POD 03 · Sprint 2 · Flask API and MySQL**

The API converts synthetic clinical notes into suggested ICD-10-CM diagnoses and ICD-10-PCS procedures. A coder reviews the suggestions, resolves clinician queries and finalises the encounter. For supported inpatient cases, the API assigns a DRG and makes the result available for monthly audit sampling.

This training project uses rule-based suggestions and a limited DRG rule set. Use synthetic data only. The project omits licensed CPT data.

[Setup](#setup) · [Run the API](#run-the-api) · [Postman demo](#postman-demo) · [API reference](#api-reference) · [Tests](#tests) · [SQL reports](#sql-reports) · [Sprint 1 CLI](#sprint-1-cli)

## Setup

### 1. Install dependencies

The development setup used Python 3.15.2, MySQL 8.4 and Windows PowerShell. Install Git and Postman for the collection demo. Package versions are pinned in [requirements.txt](requirements.txt), including Flask, Flask-SQLAlchemy, PyMySQL, Flask-Migrate, Flask-CORS and pytest.

For a fresh checkout, run these commands in PowerShell. If you already have the repository, start from its root and activate your existing environment.

```powershell
git clone --branch ShivaShankaran_Pod03_Sprint2 https://github.com/bootcamp-hackerearth/Batch-Nov-2026-03.git
Set-Location Batch-Nov-2026-03
python -m venv venv
.\venv\Scripts\Activate.ps1
python -m pip install -r requirements.txt
```

On macOS or Linux, create the environment with `python3 -m venv venv`, then run `source venv/bin/activate` before installing dependencies.

### 2. Configure MySQL

Start MySQL and use a local development account with access to the project schema. Run this in MySQL for a new installation.

```sql
CREATE DATABASE IF NOT EXISTS coding CHARACTER SET utf8mb4;
```

Create a local configuration file from the project template.

```powershell
if (-not (Test-Path .env)) { Copy-Item .env.example .env }
```

Set the database connection in `.env`. Replace the example credentials with your own and URL-encode special characters in the password. Keep this file out of Git.

```dotenv
DATABASE_URL=mysql+pymysql://USER:PASSWORD@localhost:3306/coding
```

### 3. Apply the schema

For a fresh database, run the existing migrations. If you have an unversioned database containing tables, back it up and compare its schema with the migrations before proceeding.

```powershell
python -m flask --app app:create_app db upgrade
python -m flask --app app:create_app db current
python -m flask --app app:create_app db check
```

The initial migration creates eight application tables. The audit migration adds `initial_drg_code` and `finalised_at` to `encounter`. Alembic tracks the current revision in `alembic_version`.

| Tables | Purpose |
|---|---|
| `code_set`, `code` | Versioned code descriptions, billable flags and validity periods |
| `encounter`, `note` | Visit information and signed clinical notes |
| `suggestion`, `query` | Candidate codes, supporting evidence and clarification workflow |
| `final_code`, `drg_result` | Sequenced final codes and the inpatient grouping result |

### 4. Verify reference data

Migrations create the schema. The demo also needs seeded code rows and local reference files. For an empty database, use the team's reference import process or a pre-seeded development database. Check the reference loader and its entry point before importing. The demo requires the FY2025-APR ICD-10-CM and ICD-10-PCS releases and the MS-DRG Table 5 text file under `data/ms-drg/fy2025_apr/`.

Run this read-only check in MySQL. Expect three matching rows for the demo codes.

```sql
USE coding;
SELECT cs.`system`, cs.`version`, c.code, c.description, c.billable
FROM code_set AS cs
JOIN code AS c ON c.code_set_id = cs.code_set_id
WHERE cs.`version` = 'FY2025-APR'
  AND ((cs.`system` = 'ICD-10-CM' AND c.code IN ('K3530', 'K659'))
    OR (cs.`system` = 'ICD-10-PCS' AND c.code = '0DTJ4ZZ'));
```

Check that the DRG loader finds the release.

```powershell
python -c "from coding.reference.drg_loader import load_drg; print(list(load_drg()))"
```

The list should include `drg_fy2025_apr`.

## Run the API

Start the development server from the repository root.

```powershell
python app.py
```

Open [http://127.0.0.1:5000/](http://127.0.0.1:5000/) and check for the response below.

```json
{"message": "Medical Coding API is running"}
```

For automatic escalation, activate the same environment in a second terminal and start the watcher.

```powershell
python -m flask --app app:create_app watch-queries
```

Leave the watcher running while testing escalation. It checks for overdue open queries. The configured deadline is 48 hours. The watcher checks every 60 seconds. For the local demo, start the advisor inbox in another activated terminal.

```powershell
python -m flask --app app:create_app advisor-alerts
```

The advisor terminal polls the database every five seconds. It lists active escalations at startup, prints a new alert once per query during the session and reports when it clears. Use `advisor-alerts --once` for a snapshot. The inbox displays query IDs and UTC deadlines without clinical text. Stop each process with Ctrl+C.

This is a shared local terminal for a trusted demo. It requires direct access to the project database. It does not authenticate individual advisors, send email or record delivery receipts. The inbox reflects current status only. A query closed between polls will no longer appear.

The local browser client origins are `http://localhost:5001` and `http://127.0.0.1:5001`.

## Postman demo

1. Start Flask with a seeded local test database. Each complete run saves two synthetic encounters, review decisions and a clinician query.
2. Import [HC-CP-03_Sprint2.postman_collection.json](HC-CP-03_Sprint2.postman_collection.json) into Postman.
3. Open **HC-CP-03 Sprint 2 - Demo** and choose **Run**. Use **Functional**, **Local**, **No Environment**, one iteration and all 14 requests in order.
4. Start the run. The scripts save the IDs returned by earlier requests for use in later requests.

| Requests | What to show |
|---|---|
| 01–03 | Create the inpatient encounter, inspect evidence for three suggestions and open the pending worklist. |
| 04–06 | Accept K3530, reject K659 and accept 0DTJ4ZZ. |
| 07–09 | Finalise the encounter, show DRG 399 with version FY2025-APR and retrieve the current UTC month's audit. |
| 10–12 | Create a separate encounter and query. Request 12 passes when the open query blocks finalisation with HTTP 422. |
| 13–14 | Record the clinician response, close the query and verify zero unresolved queries. |

The demonstrated collection run passed all 14 checks. Audit counts change with the database contents. A single eligible encounter can produce a sample of zero at 10%.

## API reference

Base URL is `http://127.0.0.1:5000/api/v1`. Replace path placeholders with returned IDs and send JSON bodies with `Content-Type: application/json`. The health check is at the server root.

| Method | Path | Input or behaviour |
|---|---|---|
| POST | `/encounters` | Submit patient reference, setting, dates and notes. Returns 201 with `enc_id`. |
| POST | `/encounters/<enc_id>/suggest` | Generate suggestions with confidence, code-set ID and evidence. |
| GET | `/worklist?status=pending` | Retrieve pending suggestions. |
| POST | `/suggestions/<sugg_id>/decision` | Send `decision` as `accept` or `reject` and provide `coder_id`. |
| POST | `/suggestions/<sugg_id>/review` | Review a queried suggestion after clarification. |
| POST | `/encounters/<enc_id>/queries` | Send a question and at least two options. Returns 201 with `query_id` and `due_at`. |
| POST | `/queries/<query_id>/response` | Provide `clinician_id` and a `response` matching an offered option. |
| POST | `/queries/<query_id>/close` | Provide `reviewer_id` and `reviewer_role`. Use `coder` for answered queries or `physician_advisor` for escalated queries. |
| POST | `/queries/escalate` | Escalate all overdue open queries in the configured database. |
| POST | `/encounters/<enc_id>/finalise` | Submit the ordered `codes` array. Returns the final status. |
| POST | `/encounters/<enc_id>/group` | Group a finalised inpatient encounter. Returns `drg_code` and `drg_version`. |
| GET | `/audit/monthly?year=2026&month=12` | Retrieve eligibility, selected IDs and skipped encounters for the finalisation month. |

### Example encounter

```json
{
  "patient_ref": "DEMO-001",
  "setting": "inpatient",
  "admit_date": "2025-06-03",
  "discharge_date": "2025-06-05",
  "dos": "2025-06-03",
  "payer": "Medicare",
  "initial_drg_code": "392",
  "notes": [
    {
      "author_role": "physician",
      "text": "Diagnosis: Acute appendicitis with localized peritonitis, without perforation or gangrene. Procedure: Resection of Appendix, Percutaneous Endoscopic Approach."
    }
  ]
}
```

### Example finalisation

After completing the decisions in requests 04–06, submit the following body to the finalisation endpoint.

```json
{
  "codes": [
    {"code": "K3530", "type": "dx", "seq": 1, "poa": "Y", "is_principal": true},
    {"code": "0DTJ4ZZ", "type": "px", "seq": 2, "is_principal": false}
  ]
}
```

### Workflow rules and errors

- Confidence of 0.80 or more routes a suggestion to pending review. Lower confidence requires clarification.
- Finalisation requires a coded encounter, resolved queries and completed suggestion decisions. The principal diagnosis comes first. Inpatient diagnoses require a present-on-admission (POA) indicator.
- The service date determines code validity. The discharge date determines the DRG release. The fiscal year starts on 1 October, with an April update.
- The monthly audit compares the final and initial DRG weights. A higher final weight makes an encounter eligible for sampling. Selection for review alone does not establish an error.

| HTTP status | Example |
|---|---|
| 400 | Invalid JSON body |
| 404 | Unknown encounter or query |
| 409 | Attempt to finalise an already finalised encounter |
| 422 | Unresolved query, missing POA or duplicate sequence number |

## Tests

Run from the project root with the virtual environment active.

```powershell
python -m pytest coding/tests/ -q
python -m pytest coding/tests/test_finalisation_api.py -v
python -m pytest coding/tests/test_auto_escalation.py coding/tests/test_monthly_audit.py -v
python -m pytest coding/tests/test_drg.py coding/tests/test_drg_rules.py coding/tests/test_drg_release.py -v
python -m flask --app app:create_app routes
```

The first command runs the suite. The next three rerun focused subsets. The finalisation API tests use an isolated in-memory SQLite database. The Postman collection exercises the running Flask service.

**DRG coverage.** The four procedure examples and their 20 regression encounters remain specific to FY2025-APR. A separate [T-05 case set](DRG_CASES.md) covers 20 distinct single-diagnosis respiratory examples across FY2025-APR and FY2026-OCT. Expected results come from the CMS manuals. Independent grouper validation is pending. Grouping rules and audit weights are separate. The audit uses FY2025-APR weights for April through September 2025 and FY2026-OCT weights for October 2025 through March 2026. See [Table 5 sources](DRG_CASES.md).

## SQL reports

Use a fresh MySQL client connection from the project root. The transaction demo creates and drops a procedure, so use a local development account with routine and temporary-table privileges. Routine DDL can commit pending changes.

```sql
SOURCE reports.sql;
SOURCE worklist_reports_v2.sql;
SOURCE transactions_v2.sql;
```

- `reports.sql` shows notes, suggestions, encounter counts, confidence statistics and outstanding grouping work.
- `worklist_reports_v2.sql` compares recorded and applicable code-set versions and lists overlapping validity periods. An empty second result means no overlaps were found.
- `transactions_v2.sql` restores a deleted suggestion at a savepoint, catches duplicate-key error 1062 and rolls back the synthetic records. Check for zero remaining demo rows and a passing rollback result. A separate temporary table demonstrates a successful commit.

## Sprint 1 CLI

The command-line workflow remains available independently of the Flask server.

```powershell
python main.py --help
python main.py
python main.py --encounter Patient/PAT-2025-1001
```

| Option | Purpose |
|---|---|
| `--data-dir` | Reference data directory, default `data` |
| `--encounter` | Filter by encounter UUID or patient reference |
| `--interactive` | Answer clinician questions interactively |
| `--audit-pct` | Set audit percentage, default 10 |
| `--seed` | Set the sampling seed, default 42 |


Run the reference data loader after applying database migrations.

```powershell
python -m coding.reference.seed_reference
```

The loader imports ICD-10-CM and ICD-10-PCS reference data into MySQL
in batches of 5,000 records. Existing code sets with matching record
counts are skipped. Incomplete sets trigger an error and transaction
rollback.

Expected completion message:

```text
Reference data loaded successfully
```