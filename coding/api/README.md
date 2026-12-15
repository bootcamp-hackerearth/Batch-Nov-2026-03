# Sprint 2 REST API

## Setup

Install dependencies from the repository root. Copy `.env.example` to `.env` and set `DATABASE_URL`, `SECRET_KEY`, and `CORS_ORIGINS`. Apply migrations with `.venv/bin/flask --app wsgi:app db upgrade`; load reference data with `.venv/bin/flask --app wsgi:app seed-codes`.

Download a CMS release with `.venv/bin/python -m scripts.download_code_sets --system all --year 2026 --period oct`.

## Endpoints

All routes use `/api/v1`: health; encounter create/list/read/update/delete; worklist; suggestion decisions; query create/respond/escalate/close; and audit sampling. Encounter creation accepts direct JSON, FHIR R4 DocumentReference, or a Bundle. The CORS origin defaults to `http://localhost:5001`.

## SQL reference

`sql/schema.sql` creates the eight tables. `queries.sql`, `aggregates.sql`, `joins.sql`, and `subqueries.sql` show CRUD, aggregation, join, and reporting examples.

## Ten-minute demo

1. Start MySQL and apply the schema.
2. Start Flask with `.venv/bin/flask --app wsgi:app run --port 5000`.
3. Check `/api/v1/health` and create an encounter with a note.
4. Review the encounter and worklist responses.
5. Create a documentation query, respond, and close it.
6. Demonstrate CORS from `http://localhost:5001`.
