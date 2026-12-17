"""Runtime configuration loaded from environment variables and defaults."""

import os

import dotenv

dotenv.load_dotenv()

DATABASE_URL = os.environ.get(
    "DATABASE_URL",
    "mysql+pymysql://coding_user:coding_pass@localhost:3306/coding_db",
)
SECRET_KEY = os.environ.get("SECRET_KEY", "change-me-in-env")
CORS_ORIGINS = os.environ.get("CORS_ORIGINS", "http://localhost:5001")

CONFIDENCE_THRESHOLD = 0.80
QUERY_DUE_HOURS = 48
AUDIT_SAMPLE_PCT = 10
FISCAL_YEAR_START_MONTH = 10
RANDOM_SEED = 42
