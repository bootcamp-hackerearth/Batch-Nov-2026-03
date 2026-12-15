# Operations Runbook

## Alerts and service targets

- Suggestion request latency: alert when a request exceeds 3 seconds.
- Query escalation: alert when an open query passes its 48-hour due time.
- API health: alert on non-200 responses from `/api/v1/health`.
- Database: alert when the database connection fails or a transaction rolls back.

## Diagnostics

```sh
.venv/bin/flask --app wsgi:app routes
.venv/bin/flask --app wsgi:app db current
.venv/bin/python -m pytest -q
curl -i http://localhost:5000/api/v1/health
```

Inspect application logs for request IDs, SQL errors, and query due times. Do not log clinical note text or database credentials.

## Recovery

1. Check database availability and `DATABASE_URL`.
2. Check migration state. Apply pending migrations with `flask --app wsgi:app db upgrade`.
3. Retry failed work after confirming the transaction rolled back.
4. For a late query, run the escalation endpoint and confirm its status is `escalated`.
5. Restore the latest database backup if data integrity checks fail, then rerun the code-set seeder.
