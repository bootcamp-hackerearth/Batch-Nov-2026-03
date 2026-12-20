import click
from flask import Flask, jsonify
from .settings import DevelopmentConfig
from .extensions import cors, db, migrate
from .errors import register_error_handlers


def create_app(config_object=None):
    app = Flask(__name__)
    app.config.from_object(config_object or DevelopmentConfig)
    if not app.config.get("TESTING") and not app.config.get("SQLALCHEMY_DATABASE_URI"):
        raise RuntimeError(
            "DATABASE_URL is required. Set it in .env or the environment."
        )
    db.init_app(app)
    migrate.init_app(app, db)
    cors.init_app(app, origins=app.config.get("CORS_ORIGINS", "*"))
    from . import models  # noqa: F401
    from .blueprints.encounters import bp as encounters
    from .blueprints.worklist import bp as worklist
    from .blueprints.suggestions import bp as suggestions
    from .blueprints.queries import bp as queries
    from .blueprints.audit import bp as audit

    prefix = "/api/v1"
    for blueprint in (encounters, worklist, suggestions, queries, audit):
        app.register_blueprint(blueprint, url_prefix=prefix)

    @app.get(prefix + "/health")
    def health():
        return jsonify(status="ok")

    @app.cli.command("seed-codes")
    def seed_codes_command():
        from .seed import seed_codes

        click.echo(f"Inserted {seed_codes()} reference codes")

    @app.cli.command("reset-db")
    @click.option(
        "--yes", "-y", is_flag=True, help="Skip the interactive confirmation."
    )
    @click.option(
        "--seed-codes",
        "reseed_codes",
        is_flag=True,
        help="Reload CMS code sets after clearing all tables.",
    )
    def reset_db_command(yes: bool, reseed_codes: bool) -> None:
        """Delete every row from all eight application tables."""
        if not yes and not click.confirm(
            "Delete every row from all eight coding tables? This cannot be undone."
        ):
            click.echo("Reset cancelled.")
            return

        from .models import (
            CodeModel,
            CodeSetModel,
            DRGResultModel,
            EncounterModel,
            FinalCodeModel,
            NoteModel,
            QueryModel,
            SuggestionModel,
        )

        # Child rows must be removed before their referenced parent rows.
        delete_order = (
            DRGResultModel,
            FinalCodeModel,
            SuggestionModel,
            QueryModel,
            NoteModel,
            EncounterModel,
            CodeModel,
            CodeSetModel,
        )
        deleted = {}
        try:
            for model in delete_order:
                deleted[model.__tablename__] = db.session.query(model).delete(
                    synchronize_session=False
                )
            db.session.commit()
        except Exception:
            db.session.rollback()
            raise

        click.echo(
            "Deleted rows: "
            + ", ".join(f"{table}={count}" for table, count in deleted.items())
        )
        if reseed_codes:
            from .seed import seed_codes

            result = seed_codes()
            click.echo(
                f"Reference codes restored: inserted={result['inserted']}, skipped={result['skipped']}"
            )

    register_error_handlers(app)
    return app
