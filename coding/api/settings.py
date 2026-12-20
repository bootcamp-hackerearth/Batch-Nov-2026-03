import os

from dotenv import load_dotenv

# Load the repository's local .env before the app reads database settings.
load_dotenv()

_database_url = os.environ.get("DATABASE_URL")


class BaseConfig:
    # Do not silently fall back to SQLite in development. create_app reports a
    # clear configuration error if this value is missing.
    SQLALCHEMY_DATABASE_URI = _database_url
    SQLALCHEMY_TRACK_MODIFICATIONS = False
    SECRET_KEY = os.environ.get("SECRET_KEY", "development-only")
    CORS_ORIGINS = os.environ.get("CORS_ORIGINS", "http://localhost:5001").split(",")


class DevelopmentConfig(BaseConfig):
    DEBUG = True


class TestingConfig(BaseConfig):
    TESTING = True
    SQLALCHEMY_DATABASE_URI = "sqlite:///:memory:"
    WTF_CSRF_ENABLED = False
