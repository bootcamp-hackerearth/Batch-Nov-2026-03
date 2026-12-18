import click

from flask.cli import with_appcontext
from sqlalchemy.exc import SQLAlchemyError

from coding.extensions import db
from coding.routing.escalation import escalate_overdue_queries


@click.command("escalate-queries")
@with_appcontext
def escalate_queries_command():
    """Escalate overdue clinical queries."""

    try:

        escalated_ids = escalate_overdue_queries()

        db.session.commit()

        click.echo(
            f"Escalated queries: {len(escalated_ids)}"
        )

        click.echo(
            f"Advisor notifications queued: {len(escalated_ids)}"
        )

        for query_id in escalated_ids:

            click.echo(f"Escalated query: {query_id}")

    except SQLAlchemyError:

        db.session.rollback()

        raise click.ClickException(
            "Database operation failed during escalation"
        )
