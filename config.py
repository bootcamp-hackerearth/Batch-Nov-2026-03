import os
import dotenv

dotenv.load_dotenv()

DATABASE_URL = os.environ.get('DATABASE_FILE', 'postgresql://localhost/coding')
CONFIDENCE_THRESHOLD = 0.80
QUERY_DUE_HOURS = 48
AUDIT_SAMPLE_PCT = 10
FISCAL_YEAR_START_MONTH = 10
RANDOM_SEED = 42

print(DATABASE_URL)