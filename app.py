"""Flask application factory for the HC-CP-03 Medical Coding service."""

from __future__ import annotations

from typing import Any, Optional

import click
from flask import Flask

from coding.api.encounters import encounters_bp
from coding.api.errors import register_error_handlers
from coding.api.finalisation import finalisation_bp
from coding.api.grouping import grouping_bp
from coding.api.queries import queries_bp
from coding.api.suggestions import suggestions_bp
from coding.api.worklist import worklist_bp
from config import Config
from extensions import cors, db, migrate


def create_app(
    config_object: object = Config,
    test_config: Optional[dict[str, Any]] = None,
) -> Flask:
    """Create and configure the Flask application instance."""
    app = Flask(__name__)
    app.config.from_object(config_object)

    if test_config is not None:
        app.config.update(test_config)

    db.init_app(app)
    migrate.init_app(app, db)
    cors.init_app(app, resources={r"/api/*": {"origins": ["http://localhost:5001", "*"]}})

    # Import ORM models so Flask-Migrate discovers every table.
    import models  # noqa: F401

    for bp in (
        encounters_bp,
        suggestions_bp,
        worklist_bp,
        queries_bp,
        finalisation_bp,
        grouping_bp,
    ):
        app.register_blueprint(bp)
    register_error_handlers(app)

    @app.cli.command("seed-codes")
    def seed_codes_command() -> None:
        """Seed ICD-10 and MS-DRG reference tables from data/."""
        from seed import seed_reference_codes

        sets_added, codes_added = seed_reference_codes()
        click.echo(f"Seeded {sets_added} code_set(s) and {codes_added} code(s).")

    return app
