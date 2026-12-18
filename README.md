# Medical Coding (HC-CP-03)

A Python project for processing and managing medical coding tasks.

## Prerequisites

- Python 3.11 (tested with Python 3.11.9)
- `pip`
- Git

## Setup

Clone the repository:

```bash
git clone https://github.com/bootcamp-hackerearth/Batch-Nov-2026-03.git
cd Batch-Nov-2026-03
```

Create and activate a virtual environment:

```bash
python3 -m venv venv
source venv/bin/activate
```

On Windows:

```bash
python -m venv venv
venv\Scripts\activate
```

Install the required dependencies:

```bash
pip install -r requirements.txt
```

## Running the Project

Start the application with:

```bash
python main.py
```

## Command-Line Arguments

Use the built-in help option to view the arguments supported by `main.py`:

```bash
python main.py --help
```

The script accepts the following arguments:

| Argument | Description |
|---|---|
| `-h`, `--help` | Display command-line help and exit. |
| `--data-dir DATA_DIR` | Path to reference data directory (default: data) |
| `--encounter ENCOUNTER` | Optional encounter UUID or patient_ref (e.g., Patient/PAT-2025-1001) |
| `--interactive` | Prompt interactively to answer clinician queries |
| `--audit-pct AUDIT_PCT` | Upcoding audit sample percentage (default 10) |
| `--seed SEED` | Random seed for reproducible audit sampling (default: 42)

## Key Design Decisions

- **Suggestion method:** Rules are used for this sprint. Future sprints may adopt a hybrid rules and text-model approach.
- **Confidence threshold:** The auto-suggestion versus manual-review threshold is `0.80`.
- **Licensed codes:** CPT is omitted because its licensed code set is not provided.
## Sprint 2 Documentation

- [R03 - Clinical Query Escalation](docs/query_escalation.md)

## Sprint 2 - Flask REST API and MySQL

### Overview

Sprint 2 extends the Python CLI application into a Flask REST API
with persistent MySQL storage, SQLAlchemy ORM models, database
migrations, clinical query workflows, DRG grouping, audit sampling
and advisor notification tracking.

### Technology Stack

- Python 3.11
- Flask
- MySQL
- SQLAlchemy and Flask-SQLAlchemy
- Flask-Migrate and Alembic
- Flask-CORS
- Pytest
- Postman

### Application Workflow

1. Create an encounter and submit clinical notes.
2. Generate ICD-10 diagnosis and procedure suggestions.
3. Route suggestions using the confidence threshold of 0.80.
4. Allow coders to review and accept or reject suggestions.
5. Create and resolve clinical queries when clarification is required.
6. Finalise eligible encounters.
7. Group supported inpatient encounters into MS-DRGs.
8. Evaluate initial and final DRG weights for audit eligibility.
9. Select a reproducible monthly 10% audit sample.
10. Perform an independent coder review.
11. Escalate overdue clinical queries and queue advisor notifications.

### MySQL Configuration

Create an application database in MySQL and configure the local
environment using `.env.example` as a template.

For a new local setup on Windows:

```powershell
Copy-Item .env.example .env
```

Do not overwrite an existing configured `.env` file.

Configure the following environment variables:

| Variable | Purpose |
|---|---|
| DB_HOST | MySQL server hostname |
| DB_PORT | MySQL server port |
| DB_USER | Database username |
| DB_PASSWORD | Database password |
| DB_NAME | Application database name |
| SECRET_KEY | Unique random Flask secret key |
| CORS_ALLOWED_ORIGINS | Allowed browser client origins |

Generate a random secret locally and store it in `.env`.

The `.env` file is excluded from Git. Never commit database
credentials, real patient records or secret keys.

### Database Migrations

Apply the migrations to the configured application database:

```powershell
python -m flask --app app db upgrade
```

Check the current revision:

```powershell
python -m flask --app app db current
```

The Sprint 2 migration history contains 11 revisions and creates
13 application tables.

### Load Reference Data

Run the following commands in order after applying migrations:

```powershell
python -m coding.reference.seed
python -m coding.reference.seed_drg
python -m coding.reference.seed_drg_rules
```

These commands import ICD-10 reference data, MS-DRG reference
data and the supported CSV-based DRG mapping rules.

Reference files must be present in the expected `data` directories.

### Start the API

```powershell
python -m flask --app app run
```

The local API is available at:

```text
http://127.0.0.1:5000/api/v1
```

Health check:

```powershell
curl.exe http://127.0.0.1:5000/api/v1/health
```

### REST API Endpoints

All paths below are relative to `/api/v1`.

| Method | Endpoint | Purpose |
|---|---|---|
| GET | /health | Application and database health |
| POST | /encounters | Create encounter and clinical notes |
| POST | /encounters/{enc_id}/suggest | Generate coding suggestions |
| GET | /worklist | Retrieve coder worklist |
| POST | /suggestions/{sugg_id}/decision | Accept or reject suggestion |
| POST | /encounters/{enc_id}/queries | Create clinical query |
| POST | /queries/{query_id}/response | Record clinician response |
| POST | /encounters/{enc_id}/finalise | Finalise encounter |
| POST | /encounters/{enc_id}/group | Perform DRG grouping |
| POST | /audit/sample | Generate monthly audit sample |
| GET | /audit/worklist | Retrieve audit worklist |
| POST | /audit/{enc_id}/review | Record independent audit review |
| POST | /queries/escalate | Escalate overdue queries |
| GET | /advisor/notifications | Retrieve advisor notifications |
| POST | /advisor/notifications/{query_id}/acknowledge | Acknowledge notification |

### Postman Demonstration

The reusable Postman collection contains 18 requests covering
15 API endpoints.

- [Postman collection](postman/POD3_Medical_Coding_Sprint2.postman_collection.json)
- [Detailed demonstration instructions](postman/README.md)

The main application uses MySQL. Separate audit and escalation
demonstration servers use isolated SQLite databases containing
synthetic records.

### Clinical Query Escalation

The default clinical query deadline is 48 hours.

Run the escalation command:

```powershell
python -m flask --app app escalate-queries
```

See [Clinical Query Escalation](docs/query_escalation.md)
for further details.

### SQL Reports

The following file contains executable read-only SQL queries:

[SQL demonstration reports](docs/sprint2_reports.sql)

The reports demonstrate:

- INNER JOIN and LEFT JOIN
- COUNT, SUM and GROUP BY
- COALESCE and NULL handling
- Correlated subqueries
- Worklist and reference code reporting
- Date-based code-set validity

Execute these reports using a MySQL client connected to the
configured application database.

### Transaction Verification

The F02 suggestion write transaction is tested for successful
commit and rollback after a deliberately injected database
constraint error.

The tests verify that incomplete suggestions, clinical queries
and audit records do not survive a failed transaction.

Additional tests demonstrate SQL INSERT, SELECT, UPDATE, DELETE,
COMMIT, ROLLBACK and SAVEPOINT.

Run the default SQLite transaction tests:

```powershell
python -m pytest coding/tests/test_api_transactions.py -v
```

Run the MySQL transaction tests:

```powershell
$env:F02_TEST_MYSQL = "1"
try {
    python -m pytest coding/tests/test_api_transactions.py -v
} finally {
    Remove-Item Env:F02_TEST_MYSQL
}
```

MySQL verification creates isolated temporary databases.
The configured account must have permission to create and
remove those databases.

### Migration Verification

Run:

```powershell
python -m docs.verify_migrations
```

This script verifies the full upgrade, downgrade and re-upgrade
cycle using a temporary MySQL database.

Do not perform a destructive downgrade on the main application
database for demonstration purposes.

### Automated Testing

Activate the virtual environment and execute:

```powershell
python -m pytest -q
```

Run the dedicated CORS tests:

```powershell
python -m pytest coding/tests/test_cors.py -v
```

### Sprint 2 Verification Results

Verified on 18 December 2026:

| Verification | Result |
|---|---|
| Full automated regression suite | 430 passed |
| Dedicated CORS tests | 6 passed |
| SQLite transaction tests | 3 passed |
| Separate MySQL transaction tests | 3 passed |
| Postman requests | 18 manually verified |
| REST API endpoints | 15 manually verified |
| MySQL SQL reports | 4 executed successfully |
| Migration upgrade | 11 revisions passed |
| Migration downgrade | 11 revisions passed |
| Migration re-upgrade | 11 revisions passed |
| Application tables restored | 13 |

The dedicated SQLite and CORS tests are included in the
430-test regression suite.

### Current Scope and Limitations

- Coding suggestions use rule-based classification and evidence.
- CPT codes are excluded because the licensed code set is not provided.
- The current CSV-based DRG grouper supports four provisional mappings.
- Comprehensive MS-DRG grouping and independently validated 20-case
  coverage are not established by the current implementation.
- Advisor acknowledgment tracks notification status internally.
  It does not confirm external email delivery or clinical query resolution.
- The demonstration uses synthetic encounter data.
- Migration verification covers online MySQL schema operations,
  not preservation of data during destructive downgrades.
- The Flask development server is not intended for production deployment.
- Passing automated tests do not independently establish clinical accuracy
  or production readiness.
