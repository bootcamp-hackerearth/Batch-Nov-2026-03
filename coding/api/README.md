# Sprint 2 REST API

## Setup

Install dependencies from the repository root. As a MySQL administrator, create `coding_db`, create a dedicated `'coding_app'@'localhost'` account, and grant it only the required privileges on `coding_db.*` (`SELECT`, `INSERT`, `UPDATE`, `DELETE`, `CREATE`, `ALTER`, `DROP`, `INDEX`, and `REFERENCES`). Copy `.env.example` to `.env`, URL-encode the account password in `DATABASE_URL`, and set `SECRET_KEY` and `CORS_ORIGINS`. Keep `.env` private and untracked. Run `.venv/bin/flask --app wsgi:app db upgrade`, then `.venv/bin/flask --app wsgi:app seed-codes`.

To reset the database for a fresh Postman demo, run `.venv/bin/flask --app wsgi:app reset-db --yes --seed-codes`. This deletes every row from all eight tables, then reloads the reference code sets required for suggestions, finalisation, and DRG grouping. The command prompts for confirmation unless `--yes` is supplied. Omit `--seed-codes` to leave all eight tables empty, then run `seed-codes` separately when ready.

Download a CMS release with `.venv/bin/python -m scripts.download_code_sets --system all --year 2026 --period oct`.

## Endpoints

All API routes use `/api/v1`.

`POST /encounters` accepts direct JSON: `{ "encounter": { "enc_id": "optional UUIDv4", "patient_ref": "Patient/...", "setting": "inpatient|outpatient", "admit_date": "YYYY-MM-DD", "discharge_date": "YYYY-MM-DD", "date_of_service": "YYYY-MM-DD", "payer": "..." }, "notes": [{ "note_id": "optional UUIDv4", "author_role": "physician|nurse|other", "text": "...", "signed_at": "ISO-8601 timestamp" }] }`. It also accepts the encounter fields at the top level. Supplied UUIDs are preserved, so the POD 3 fixtures keep their documented encounter and note IDs. New IDs are generated when omitted.

| Method | Path | Purpose |
|---|---|---|
| GET | `/health` | Check API readiness |
| POST, GET | `/encounters` | Create from direct patient JSON; list encounters |
| GET, PUT, DELETE | `/encounters/<enc_id>` | Read, update, or delete an encounter |
| POST | `/encounters/<enc_id>/suggest` | Generate evidence-linked suggestions; `?simulate_error=true` checks rollback in testing mode |
| GET | `/worklist?status=suggested` | List encounters with pending suggestion and query counts |
| POST | `/suggestions/<sugg_id>/decision` | Accept or reject a pending suggestion |
| POST | `/encounters/<enc_id>/queries` | Create a query with at least two options; the API adds `other` and `clinically undetermined` |
| POST | `/queries/<query_id>/response` | Record a response that matches an option |
| POST | `/queries/<query_id>/escalate` | Escalate an open query after its 48-hour due time; other query states return `409` |
| POST | `/queries/<query_id>/close` | Close an answered or escalated query |
| POST | `/encounters/<enc_id>/finalise` | Validate and save final diagnosis and procedure codes |
| POST | `/encounters/<enc_id>/group` | Assign an inpatient MS-DRG to a final encounter |
| GET | `/audit/sample` | Return the deterministic audit sample |

Malformed request data returns `400`; business-rule violations return `422`; invalid workflow state returns `409`. CORS allows the configured origins. The default is `http://localhost:5001`.

## SQL reference

`sql/schema.sql` is an alternative manual-bootstrap script. Do not run it together with the Alembic migration command above. `queries.sql`, `aggregates.sql`, `joins.sql`, and `subqueries.sql` show CRUD, aggregation, join, and reporting examples.

## Ten-minute demo

1. Start MySQL, apply migrations, and run `seed-codes` as shown in Setup.
2. Start the API with `.venv/bin/flask --app wsgi:app run --port 5000`.
3. Run `.venv/bin/flask --app wsgi:app reset-db --yes --seed-codes` for a clean database with reference codes restored.
4. Import `postman/HC-CP-03_Sprint2.postman_collection.json` into Postman. Set its `base` variable to `http://localhost:5000/api/v1`.
5. Use the collection folders in design order: Health, create and read the single PAT-2025-1001 encounter, then run worklist, query, finalization, grouping, and audit requests. The create request contains this patient's exact encounter and clinical note details from the POD 3 FY2025 April specification.
6. For the expected successful workflow, close open queries and resolve any pending suggestions before finalizing. The API keeps the encounter `queried` or `suggested` while work remains. The MS-DRG result for the fixture should be `322`.
7. Run the collection with Postman's Collection Runner to execute its request tests. The fresh query escalation request expects `409` until its 48-hour due time has passed. The API acceptance test verifies the successful overdue escalation. Run deletion last if you want to verify that CRUD operation.

Run the planned API acceptance cases with `.venv/bin/python -m pytest coding/tests/test_api_acceptance.py coding/tests/test_api_sprint2.py coding/tests/test_finalisation.py coding/tests/test_drg_rules.py -q`. The acceptance suite covers T-01 through T-08, rollback, CORS, and the 100-encounter audit sample.

The API uses the `msdrg` Python package (Bedrock-Billing/mz-drg) for MS-DRG assignment. The package selects a CMS grouper version from the discharge date and includes its grouper data. The group request accepts optional `age`, `sex` (`0` male, `1` female, `2` unknown), and `discharge_status` claim fields. The encounter schema does not store those values. The package currently documents support through FY2027 October; FY2027 April is not available in the package version used here.
