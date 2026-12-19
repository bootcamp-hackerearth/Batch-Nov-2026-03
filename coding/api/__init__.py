"""Flask application factory for the Medical Coding API."""

from __future__ import annotations

from flask import Flask, jsonify
from werkzeug.exceptions import HTTPException

from coding.api.extensions import db, migrate


def create_app(test_config: dict | None = None) -> Flask:
    app = Flask(__name__)

    # Load default configuration, then apply any test overrides
    app.config.from_object("coding.api.config.Config")
    if test_config:
        app.config.update(test_config)

    # Initialize extensions
    db.init_app(app)
    migrate.init_app(app, db)

    # Ensure all SQLAlchemy models are registered with metadata
    import coding.api.models  # noqa: F401

    from coding.api.routes.audit import audit_bp
    from coding.api.routes.codes import codes_bp
    from coding.api.routes.drg import drg_bp
    from coding.api.routes.encounters import encounters_bp
    from coding.api.routes.queries import queries_bp
    from coding.api.routes.suggestions import suggestions_bp
    from coding.api.routes.worklist import worklist_bp

    app.register_blueprint(encounters_bp)
    app.register_blueprint(codes_bp)
    app.register_blueprint(suggestions_bp)
    app.register_blueprint(queries_bp)
    app.register_blueprint(worklist_bp)
    app.register_blueprint(drg_bp)
    app.register_blueprint(audit_bp)

    @app.errorhandler(HTTPException)
    def handle_http_exception(exc: HTTPException):
        return jsonify({"error": exc.description or exc.name}), exc.code

    return app
