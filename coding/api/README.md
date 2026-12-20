# Medical Coding REST API (`HC-CP-03`)

Flask REST API (`/api/v1`) backed by MySQL for managing medical coding encounters, automated code suggestions, coder worklists, clinician queries, finalisation rules, MS-DRG grouping, and upcoding audits.

## Prerequisites

- Python 3.8+
- MySQL server (with a `medical_coding` database)
- Virtual environment with dependencies installed (`pip install -r requirements.txt`)

## Setup & Running

1. **Configure environment:**
   Set `DATABASE_URL` in `.env` (see `.env.example`).

2. **Run database migrations:**
   ```powershell
   .\.venv\Scripts\python.exe -m flask --app app.py db upgrade
   ```

3. **Seed reference code sets (`code_set` and `code` from `data/`):**
   ```powershell
   .\.venv\Scripts\python.exe -m flask --app app.py seed-codes
   ```

4. **Start the API server:**
   ```powershell
   .\.venv\Scripts\python.exe -m flask --app app.py run --port 5000
   ```
   Base URL: `http://127.0.0.1:5000/api/v1`

---

## Endpoints

### System & Health
| Method | Endpoint | Description |
|---|---|---|
| `GET` | `/api/v1/health` | Service health check |

### Encounters
| Method | Endpoint | Description |
|---|---|---|
| `POST` | `/api/v1/encounters` | Create a new encounter (with clinical notes) |
| `GET` | `/api/v1/encounters` | List encounters |
| `GET` | `/api/v1/encounters/<enc_id>` | Get encounter details |
| `DELETE` | `/api/v1/encounters/<enc_id>` | Delete an encounter |

### Suggestions & Coder Worklist
| Method | Endpoint | Description |
|---|---|---|
| `POST` | `/api/v1/encounters/<enc_id>/suggest` | Generate code suggestions for an encounter |
| `GET` | `/api/v1/worklist` | Retrieve the coder review worklist |
| `POST` | `/api/v1/suggestions/<sugg_id>/decision` | Accept, reject, or modify a suggestion |

### Clinician Queries
| Method | Endpoint | Description |
|---|---|---|
| `POST` | `/api/v1/encounters/<enc_id>/queries` | Create a clinician query for an encounter |
| `POST` | `/api/v1/queries/<query_id>/response` | Submit a clinician response to a query |
| `POST` | `/api/v1/queries/<query_id>/close` | Close a clinician query |

### Finalisation, Grouping & Audit
| Method | Endpoint | Description |
|---|---|---|
| `POST` | `/api/v1/encounters/<enc_id>/finalise` | Finalise an encounter (runs validation rules) |
| `POST` | `/api/v1/encounters/<enc_id>/group` | Run MS-DRG grouping for an encounter |
| `GET` | `/api/v1/audit/sample` | Retrieve an upcoding audit sample |

---

## Demo & Postman Collections

Two Postman collections are included to walk through the API end-to-end:

- `HC-CP-03_FY2025_Apr_Demo.postman_collection.json` — Sequential 7-part demo:
  0. App Factory & Error Handlers (health, CORS preflight, 404)
  1. Encounter Creation and CRUD
  2. Suggestions Generator & Rollback
  3. Coder Worklist & Suggestion Decisions
  4. Clinician Queries
  5. Finalisation & Rules (`T-02`, `T-07`, `T-08`)
  6. MS-DRG Grouping & Upcoding Audit
- `postman/HC-CP-03_Sprint2.postman_collection.json` — Sprint 2 collection

Collection variables (`baseUrl`, `enc_id`, `sugg_id`, `query_id`) are automatically populated by test scripts as you run requests in order.
