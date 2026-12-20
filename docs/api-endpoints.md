# API Endpoints

All API routes use `/api/v1`.

`POST /encounters` accepts direct JSON: `{ "encounter": { "enc_id": "optional UUIDv4", "patient_ref": "Patient/...", "setting": "inpatient|outpatient", "admit_date": "YYYY-MM-DD", "discharge_date": "YYYY-MM-DD", "date_of_service": "YYYY-MM-DD", "payer": "..." }, "notes": [{ "note_id": "optional UUIDv4", "author_role": "physician|nurse|other", "text": "...", "signed_at": "ISO-8601 timestamp" }] }`. It also accepts the encounter fields at the top level. Supplied UUIDs are preserved, so the POD 3 fixtures keep their documented encounter and note IDs. New IDs are generated when omitted.

| Method | Path | Purpose |
| --- | --- | --- |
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
