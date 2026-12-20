"""Local advisor terminal for the Sprint 2 demo. No external messaging."""
import time

import click

from coding.models import Query
from extensions import db


def active_alerts():
    try:
        rows = (db.session.query(Query.query_id, Query.due_at)
                .filter(Query.status == "escalated")
                .order_by(Query.due_at, Query.query_id).all())
        return [(qid, due.isoformat() + "Z") for qid, due in rows]
    finally:
        # End the read transaction before polling again under MySQL repeatable read.
        db.session.remove()


def show_alerts(rows, previous):
    current = {qid for qid, _ in rows}
    for qid, due in rows:
        if qid not in previous:
            click.echo(f"ADVISOR ALERT | Query {qid} | Due {due} | Review required")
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
