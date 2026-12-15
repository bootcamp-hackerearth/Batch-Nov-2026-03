from flask import Flask, jsonify
from .config import DevelopmentConfig
from .extensions import cors, db, migrate
from .errors import register_error_handlers

def create_app(config_object=None):
    app=Flask(__name__)
    app.config.from_object(config_object or DevelopmentConfig)
    if not app.config.get("TESTING") and not app.config.get("SQLALCHEMY_DATABASE_URI"):
        raise RuntimeError("DATABASE_URL is required. Set it in .env or the environment.")
    db.init_app(app); migrate.init_app(app,db); cors.init_app(app, origins=app.config.get("CORS_ORIGINS", "*"))
    from . import models  # noqa: F401
    from .blueprints.encounters import bp as encounters
    from .blueprints.worklist import bp as worklist
    from .blueprints.suggestions import bp as suggestions
    from .blueprints.queries import bp as queries
    from .blueprints.audit import bp as audit
    prefix="/api/v1"
    for blueprint in (encounters,worklist,suggestions,queries,audit):app.register_blueprint(blueprint,url_prefix=prefix)
    @app.get(prefix+"/health")
    def health(): return jsonify(status="ok")
    @app.cli.command("seed-codes")
    def seed_codes_command():
        from .seed import seed_codes
        click.echo(f"Inserted {seed_codes()} reference codes")
    import click
    register_error_handlers(app)
    return app
