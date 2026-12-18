# Sprint 2 API Demonstration

## Medical Coding - HC-CP-03, POD 3

This collection contains 18 requests covering 15 REST API endpoints.

## Setup

Activate the project's virtual environment and ensure that the
MySQL database, migrations and reference data are configured.

## Start the servers

Open three separate terminals from the project root.

Main MySQL application:

```powershell
python -m flask --app app run
```

Audit demonstration:

```powershell
python -m postman.demo_server audit
```

Escalation demonstration:

```powershell
python -m postman.demo_server escalation
```

The servers use ports 5000, 5001 and 5002 respectively.

The audit and escalation demonstration servers use temporary SQLite
databases populated with synthetic test records.

## Import Postman collection

Import POD3_Medical_Coding_Sprint2.postman_collection.json.

Execute requests sequentially from 01 through 15, including
05B, 07B and 05C in their saved order.

Collection variables automatically capture encounter, suggestion,
manual query, audit and notification identifiers.

## Automatic clinical query lookup

Before executing request 07B, retrieve the current encounter ID
and queried suggestion ID from the Postman collection variables.

Run:

```powershell
python -m postman.lookup_query --enc-id ENCOUNTER_ID --suggestion-id SUGGESTION_ID
```

Replace ENCOUNTER_ID and SUGGESTION_ID with the current values.

Copy the returned query ID into the automatic_query_id
collection variable, then continue with request 07B.

## Expected demonstration results

- Encounter creation: HTTP 201.
- Code suggestion generation with confidence and evidence.
- Coder acceptance and rejection.
- Clinical query creation and response.
- Encounter finalisation.
- DRG 470 using FY2025_APR for the synthetic knee replacement case.
- Monthly audit: 10 eligible encounters, 1 selected.
- Independent audit review.
- Overdue query escalation and advisor notification.
- Advisor notification acknowledgment.

## Repeat the demonstration

Create a fresh encounter to repeat the main coding workflow.

Restart the audit and escalation demo servers before repeating
their respective requests.

Temporary demonstration records are removed when their servers exit
normally.

## Verification and limitations

- 421 existing automated tests passed before demo tooling was added.
- All 15 application API endpoints verified in Postman.
- All 18 reusable requests manually verified.
- Core coding workflow tested with MySQL.
- Audit and escalation demos use isolated synthetic SQLite datasets.
- Current CSV-based DRG grouping supports four provisional mappings.
- Comprehensive DRG grouping and independently validated 20-case
  coverage remain outside the currently verified implementation.
- Advisor acknowledgment records notification delivery status;
  it does not imply external email delivery or clinical query resolution.
- Flask development servers are intended for local demonstration only.
