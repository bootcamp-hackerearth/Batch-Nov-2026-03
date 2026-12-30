from coding.api.advisor import advisor_alerts
from coding.api.dashboard import dashboard_bp
from coding.api.audit import audit_bp
from coding.api.grouping import grouping_bp
from coding.api.finalisation import finalisation_bp
from coding.api.queries import query_bp, watch_queries
from coding.api.worklist import worklist_bp
from flask import Flask, jsonify
from config import DATABASE_URL
from extensions import db,migrate,cors
from coding.api.encounters import encounter_bp
from coding.api.suggestions import suggestion_bp
import coding.models


def create_app():
    
    app = Flask(__name__)

    app.config["SQLALCHEMY_DATABASE_URI"] = DATABASE_URL
    app.config["SQLALCHEMY_TRACK_MODIFICATIONS"] = False

    db.init_app(app)
    migrate.init_app(app, db)

    cors.init_app(
    app,
    resources={
        r"/api/.*": {
            "origins": [
                "http://localhost:5001",
                "http://127.0.0.1:5001"
            ]
        }
    }
)

    app.register_blueprint(encounter_bp)
    app.register_blueprint(suggestion_bp)
    app.register_blueprint(worklist_bp)
    app.register_blueprint(query_bp)
    app.register_blueprint(finalisation_bp)
    app.register_blueprint(grouping_bp)
    app.register_blueprint(audit_bp)
    app.register_blueprint(dashboard_bp)
    app.cli.command("advisor-alerts")(advisor_alerts)
    app.cli.command("watch-queries")(watch_queries)

    @app.get("/")
    def home():
        return jsonify({"message": "Medical Coding API is running"})

    return app


if __name__ == "__main__":
    app = create_app()
    app.run()