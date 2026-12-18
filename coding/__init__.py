import os

from flask import Flask, jsonify
from flask_cors import CORS
from sqlalchemy import text

from config import DATABASE_URL
from coding.extensions import db, migrate
from coding import models


from coding.api.encounters import encounter_bp
from coding.api.suggestions import suggestion_bp
from coding.api.worklist import worklist_bp
from coding.api.queries import query_bp
from coding.api.finalisation import finalisation_bp
from coding.api.grouping import grouping_bp
from coding.api.audit import audit_bp
from coding.routing.escalation_cli import escalate_queries_command


def create_app(test_config=None):

    app = Flask(__name__)

    app.config["SQLALCHEMY_DATABASE_URI"] = DATABASE_URL
    app.config["SQLALCHEMY_TRACK_MODIFICATIONS"] = False
    app.config["SECRET_KEY"] = os.getenv("SECRET_KEY")

    app.config["CORS_ALLOWED_ORIGINS"] = [
        origin.strip()
        for origin in os.getenv(
            "CORS_ALLOWED_ORIGINS",
            "http://localhost:5001,http://127.0.0.1:5001"
        ).split(",")
        if origin.strip()
    ]

    if test_config is not None:
        app.config.update(test_config)

    CORS(
        app,
        resources={
            r"/api/v1/.*": {
                "origins": app.config["CORS_ALLOWED_ORIGINS"]
            }
        },
        supports_credentials=False,
        always_send=False
    )

    db.init_app(app)
    migrate.init_app(app, db)

    @app.get("/api/v1/health")
    def health():

        db.session.execute(text("SELECT 1"))

        return jsonify({
            "status": "healthy",
            "application": "Medical Coding",
            "database": "connected",
            "sprint": 2
        }), 200

    app.register_blueprint(encounter_bp)
    app.register_blueprint(suggestion_bp)
    app.register_blueprint(worklist_bp)
    app.register_blueprint(query_bp)
    app.register_blueprint(finalisation_bp)
    app.register_blueprint(grouping_bp)
    app.register_blueprint(audit_bp)

    app.cli.add_command(escalate_queries_command)

    return app