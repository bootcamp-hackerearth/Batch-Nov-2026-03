import os
from dotenv import load_dotenv
from sqlalchemy.engine import URL

load_dotenv()

DATABASE_URL = URL.create(
    drivername="mysql+pymysql",
    username=os.getenv("DB_USER"),
    password=os.getenv("DB_PASSWORD"),
    host=os.getenv("DB_HOST", "localhost"),
    port=int(os.getenv("DB_PORT", "3306")),
    database=os.getenv("DB_NAME"),
    query={"charset": "utf8mb4"},
)

CONFIDENCE_THRESHOLD = 0.80
QUERY_DUE_HOURS = 48
AUDIT_SAMPLE_PCT = 10
FISCAL_YEAR_START_MONTH = 10
RANDOM_SEED = 42