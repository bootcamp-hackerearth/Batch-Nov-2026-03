
from flask import Flask
from coding.api.extensions import db, migrate


def create_app():
    app = Flask(__name__)

    # Load configuration
    app.config.from_object("coding.api.config.Config")

    # Initialize extensions
    db.init_app(app)
    migrate.init_app(app, db)

    import coding.api.models

    from coding.api.routes.encounters import encounters_bp
    app.register_blueprint(encounters_bp)

    from coding.api.routes.suggestions import suggestions_bp
    app.register_blueprint(suggestions_bp)

    from coding.api.routes.worklist import worklist_bp
    app.register_blueprint(worklist_bp)

    from coding.api.routes.queries import queries_bp
    app.register_blueprint(queries_bp)

    return app
