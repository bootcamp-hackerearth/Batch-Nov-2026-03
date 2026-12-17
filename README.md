# Medical Coding (HC-CP-03)

## Problem

Medical coding teams must turn clinical documentation into accurate, evidence-backed diagnosis and procedure codes. Manual review takes time and can lead to inconsistent code selection, missed documentation queries, and incorrect DRG grouping. This application supports a traceable workflow from clinical notes to coder review and final codes.

## Setup

Use Python 3.10 or later. Create a virtual environment, install `requirements.txt`, copy `.env.example` to `.env`, and set a URL-encoded password for your project-scoped MySQL user in `DATABASE_URL`. Keep the real password in `.env`; do not commit it.

As a MySQL administrator, create the project database and user. Replace the password placeholder with a strong password:

```sql
CREATE DATABASE IF NOT EXISTS coding_db CHARACTER SET utf8mb4 COLLATE utf8mb4_unicode_ci;
CREATE USER 'coding_app'@'localhost' IDENTIFIED BY 'REPLACE_WITH_A_STRONG_PASSWORD';
GRANT SELECT, INSERT, UPDATE, DELETE, CREATE, ALTER, DROP, INDEX, REFERENCES
  ON coding_db.* TO 'coding_app'@'localhost';
SHOW GRANTS FOR 'coding_app'@'localhost';
```

The privileges are scoped to `coding_db.*`. Use migrations below to create tables; do not also run `sql/schema.sql`, which is a separate manual-bootstrap path.

```sh
python3 -m venv .venv
.venv/bin/pip install -r requirements.txt
cp .env.example .env
.venv/bin/flask --app wsgi:app db upgrade
.venv/bin/flask --app wsgi:app seed-codes
.venv/bin/flask --app wsgi:app run
```

## Reference code sets

Download and validate CMS files with:

```sh
.venv/bin/python -m scripts.download_code_sets --system all --year 2026 --period oct
```

Use `--url` to provide a release archive directly. The downloader stores data under `data/` and parses each file after download.

## Design decisions

- Rule-based suggestions provide explainable code candidates with note and sentence evidence.
- A confidence threshold of `0.80` sends candidates to the coder worklist. Lower confidence creates a documentation query.
- The application uses ICD-10-CM, ICD-10-PCS, and MS-DRG reference data. It does not include CPT because the licensed data is not available.
- A clinician query is due after 48 hours. Finalisation checks unresolved queries, principal diagnosis sequencing, and inpatient POA indicators.
- Direct patient encounter JSON carries demographics, encounter dates, payer, and signed clinical notes into the same coding workflow.

## Project layout

- `coding/` contains the application package. Domain modules, API routes, reference data loaders, and workflow services live here.
- `coding/settings.py` contains shared application settings. `coding/api/settings.py` contains Flask API environment configurations.
- `coding/tests/` contains automated tests, matching the package layout in the sprint plan.
- `data/` contains reference files and demo fixtures. `scripts/` contains command-line utilities.
- `migrations/` contains Alembic migrations. `sql/` contains optional manual schema and query examples.
- `postman/` contains the API demonstration collection. `docs/` contains detailed API and demo guidance.
- `main.py` runs the command-line coding workflow. `wsgi.py` exposes the Flask API application.

Read the [API setup and demo guide](docs/api-demo.md) for endpoint details and the Postman workflow.
