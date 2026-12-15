# Sprint 2 REST API

## Setup

Install dependencies from the repository root. As a MySQL administrator, create `coding_db`, create a dedicated `'coding_app'@'localhost'` account, and grant it only the required privileges on `coding_db.*` (`SELECT`, `INSERT`, `UPDATE`, `DELETE`, `CREATE`, `ALTER`, `DROP`, `INDEX`, and `REFERENCES`). Copy `.env.example` to `.env`, URL-encode the account password in `DATABASE_URL`, and set `SECRET_KEY` and `CORS_ORIGINS`. Keep `.env` private and untracked. Run `.venv/bin/flask --app wsgi:app db upgrade`, then `.venv/bin/flask --app wsgi:app seed-codes`.

Download a CMS release with `.venv/bin/python -m scripts.download_code_sets --system all --year 2026 --period oct`.

## Endpoints

All routes use `/api/v1`: health; encounter create/list/read/update/delete; worklist; suggestion decisions; query create/respond/escalate/close; and audit sampling. Encounter creation accepts direct JSON, FHIR R4 DocumentReference, or a Bundle. The CORS origin defaults to `http://localhost:5001`.

## SQL reference

`sql/schema.sql` is an alternative manual-bootstrap script. Do not run it together with the Alembic migration command above. `queries.sql`, `aggregates.sql`, `joins.sql`, and `subqueries.sql` show CRUD, aggregation, join, and reporting examples.

## Ten-minute demo

1. Start MySQL, create the database-scoped user, and apply migrations.
2. Start Flask with `.venv/bin/flask --app wsgi:app run --port 5000`.
3. Check `/api/v1/health` and create an encounter with a note.
4. Review the encounter and worklist responses.
5. Create a documentation query, respond, and close it.
6. Demonstrate CORS from `http://localhost:5001`.
