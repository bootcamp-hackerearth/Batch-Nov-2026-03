# Medical Coding System · Sprint 3

The Bootstrap 5 interface uses Fetch with the Flask API. Use synthetic data on loopback only. Reviewer IDs identify demo actions and do not authenticate users.

## Setup

Use the existing checkout on the Sprint 3 branch. The ignored .env stays in the same directory when branches change. Point DATABASE_URL at coding_sprint3 before starting either process. If returning to Sprint 2, stop the processes and restore the Sprint 2 database setting first.

For a fresh installation, create the schema once in MySQL.

```sql
CREATE DATABASE coding_sprint3 CHARACTER SET utf8mb4;
```

In PowerShell from the repository root, activate the virtual environment and check the selected database. Keep credentials private.

```powershell
.\venv\Scripts\Activate.ps1
python -m pip install -r requirements.txt
python -c "from config import DATABASE_URL; from sqlalchemy.engine import make_url; print(make_url(DATABASE_URL).database)"
```

Proceed only when the last command prints coding_sprint3.

```powershell
python -m flask --app app:create_app db upgrade
python -m flask --app app:create_app db current
python -m flask --app app:create_app db check
python -m coding.reference.seed_reference
python -m pytest coding/tests/test_auto_escalation.py -v
python app.py
```

Expected migration head is 7e31b26490da. The new column query.escalated_at is nullable so earlier records retain unknown timing. Downgrading to c746479c133c deletes this column and its data. The original Sprint 2 database needs no change.

## Launch the demo

Keep Flask running. In each additional terminal, open the same project directory and activate the same venv. Run one command per terminal.

```powershell
python -m http.server 5001 --bind 127.0.0.1 --directory frontend
python -m flask --app app:create_app watch-queries
python -m flask --app app:create_app advisor-alerts
```

Visit http://127.0.0.1:5001/ and select New encounter, Use sample encounter, Create encounter and Generate suggestions. The first suggestion run may take several seconds. Close the dialog and search the Worklist by patient reference. Review the matching record.

1. Open New clinician query. Enter a question and at least two answer options on separate lines. Demonstrate the blocked finalisation message. Enter CLIN001 and select a response. Enter CODER001 in Reviewer ID and close the answered query.
2. Enter the reviewer ID for each decision. Accept K3530, reject K659 and accept 0DTJ4ZZ in this synthetic case. Select Review final codes, choose K3530 as principal and Y for POA, then finalise and group. Expect 399 and FY2025-APR.
3. Open Audit and request the UTC finalisation month. Small sample sizes may produce zero selected records.
4. For the reviewer feedback demo, run the following command once in another activated terminal. Each run inserts one new synthetic encounter and query into coding_sprint3. It dates the question 48 hours and 15 minutes earlier. The watcher handles all overdue open queries in this test schema.

```powershell
python demo_overdue.py
```

Wait up to one minute for the watcher, then select Advisor alerts or Refresh. The Queries view refreshes every 30 seconds when visible without a dialog. Compare Created, Due, Escalation and Displayed. The database stores escalation in UTC. The browser and local inbox show IST. Displayed means the current rendering time, which can change on refresh. It does not certify delivery or reading. No email is sent. Select Review, enter ADVISOR001 and close as physician advisor. Role selection is for demonstration only.

## Verification

- Worklist shows workflow counts and database totals. GET /api/v1/dashboard/counts returns row counts for code_set, code, encounter and note. A code in multiple versions counts once per version.
- Search waits 300 ms after typing stops. Try a patient reference, an unknown value and clearing the search. Cancel a decision and verify that the code stays pending.
- R-01 checks release dates. R-02 uses the server routing threshold of 0.80 and requires query resolution for low confidence. R-03 checks the 48-hour interval. R-04 blocks review of final codes while decisions or queries remain outstanding. API validation remains authoritative.
- Run python -m pytest coding/tests/ -q. With the local API running, python run_sprint2.py adds two synthetic encounters and checks 14 API scenarios including HTTP 422.
- Check keyboard focus, labels, validation and overflow at 375, 768 and 1280 pixels. In Chrome DevTools run Lighthouse Accessibility and save the report. Automated checks cover only a subset of accessibility issues.
- Review git status and record team reviews before submitting the Sprint 3 branch. Keep Sprint 4 changes separate.
