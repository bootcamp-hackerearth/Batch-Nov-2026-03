# R03 - Clinical Query Escalation

## Overview

Clinical queries have a 48-hour response deadline.
Unanswered queries that reach their deadline are automatically
escalated and an internal advisor notification is queued.

## Business Rules

- Only open, unanswered queries are eligible for escalation.
- Escalation occurs when the current UTC time reaches the deadline.
- Answered, closed and already escalated queries are excluded.
- Finalised encounters are excluded.
- Duplicate escalation and notifications are prevented.
- Escalated queries remain unresolved until a clinician responds.
- Escalation history is preserved after a late response.

## REST API Endpoints

| Method | Endpoint | Purpose |
|---|---|---|
| POST | /api/v1/queries/escalate | Escalate overdue queries |
| GET | /api/v1/advisor/notifications | List advisor notifications |
| POST | /api/v1/advisor/notifications/{query_id}/acknowledge | Acknowledge notification |
| POST | /api/v1/queries/{query_id}/response | Submit clinician response |
| GET | /api/v1/worklist?status=queried | View unresolved clinical work |

The notification endpoint supports pending, delivered and all filters.

The worklist response field open_queries includes both open
and escalated queries for backward compatibility.

## Manual CLI Execution

Run from the repository root with the virtual environment active:

```powershell
python -m flask --app app escalate-queries
```

## Automatic Windows Scheduler Setup

Prerequisites:

- MySQL service running.
- Database migrations applied.
- Local .env file configured.
- Python virtual environment available at .venv.

Run the following PowerShell commands from the repository root:

```powershell
$projectPath = (Get-Location).Path
$pythonPath = Join-Path $projectPath ".venv\Scripts\python.exe"

$action = New-ScheduledTaskAction `
    -Execute $pythonPath `
    -Argument "-m flask --app app escalate-queries" `
    -WorkingDirectory $projectPath

$trigger = New-ScheduledTaskTrigger `
    -Once `
    -At (Get-Date).AddMinutes(1) `
    -RepetitionInterval (New-TimeSpan -Minutes 5)

$settings = New-ScheduledTaskSettingsSet `
    -StartWhenAvailable `
    -AllowStartIfOnBatteries `
    -DontStopIfGoingOnBatteries `
    -MultipleInstances IgnoreNew

Register-ScheduledTask `
    -TaskName "POD3-MedicalCoding-QueryEscalation" `
    -Action $action `
    -Trigger $trigger `
    -Settings $settings
```

## Scheduler Verification

```powershell
Get-ScheduledTask -TaskName "POD3-MedicalCoding-QueryEscalation"

Get-ScheduledTaskInfo -TaskName "POD3-MedicalCoding-QueryEscalation"
```

A LastTaskResult of 0 indicates successful execution.

## Disable or Remove Scheduler

```powershell
Disable-ScheduledTask -TaskName "POD3-MedicalCoding-QueryEscalation"
```

To enable it again:

```powershell
Enable-ScheduledTask -TaskName "POD3-MedicalCoding-QueryEscalation"
```

To remove it:

```powershell
Unregister-ScheduledTask -TaskName "POD3-MedicalCoding-QueryEscalation" -Confirm:$false
```

## Testing Results

Verified on 17 December 2026:

| Test Area | Result |
|---|---|
| Escalation service | 18 passed |
| Escalation API and CLI | 19 passed |
| Coder worklist | 15 passed |
| MySQL integration checks | 9 passed |
| Combined regression suite | 199 passed |
| Automatic scheduled execution | Successful |

The combined regression suite includes the dedicated automated tests.
MySQL integration checks use temporary records and transaction rollback.

## Implementation Limitations

- Notifications are internal database-backed notifications.
- Delivered status represents internal acknowledgment, not email delivery.
- Production authentication and authorization are not implemented.
- The scheduler requires an available Windows computer and MySQL service.
- The five-minute polling interval can introduce an escalation delay.
- Concurrent MySQL escalation execution has not been independently tested.
- Scheduler registration is local and must be repeated on other computers.
