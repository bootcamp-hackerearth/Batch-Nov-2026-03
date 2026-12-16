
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

    return app
