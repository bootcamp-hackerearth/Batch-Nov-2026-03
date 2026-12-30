"""Local advisor terminal for the Sprint 2 demo. No external messaging."""
import time
from datetime import datetime, timezone, timedelta


def india_time(value):
    if value is None:
        return "unknown"
    return (value + timedelta(hours=5, minutes=30)).strftime("%Y-%m-%d %H:%M:%S IST")

import click

from coding.models import Query
from extensions import db


def active_alerts():
    try:
        rows = (db.session.query(Query.query_id, Query.created_at, Query.due_at, Query.escalated_at)
                .filter(Query.status == "escalated")
                .order_by(Query.due_at, Query.query_id).all())
        now = datetime.now(timezone.utc).replace(tzinfo=None)
        return [
            (qid, f"{india_time(due)} | Created {india_time(created)} | "
             f"Escalated {india_time(escalated)} | "
             f"Overdue {max(0, int((now - due).total_seconds() // 60))} min")
            for qid, created, due, escalated in rows
        ]
    finally:
        # End the read transaction before polling again under MySQL repeatable read.
        db.session.remove()


def show_alerts(rows, previous):
    current = {qid for qid, _ in rows}
    for qid, due in rows:
        if qid not in previous:
            shown = india_time(datetime.now(timezone.utc).replace(tzinfo=None))
            click.echo(f"ADVISOR ALERT | Query {qid} | Due {due} | Displayed {shown} | Review required")
    for qid in sorted(previous - current):
        click.echo(f"Cleared | Query {qid}")
    return current


@click.option("--once", is_flag=True, help="List active alerts and exit.")
@click.option("--interval", type=click.IntRange(min=1), default=5, show_default=True)
def advisor_alerts(once, interval):
    """Display escalated queries in the local physician advisor terminal."""
    previous = None
    click.echo("Physician advisor inbox")
    while True:
        current = show_alerts(active_alerts(), previous or set())
        if current != previous:
            click.echo(f"Active alerts: {len(current)}")
        if once:
            return
        previous = current
        time.sleep(interval)
