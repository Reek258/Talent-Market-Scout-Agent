"""Config and thresholds."""
from __future__ import annotations

import os
from dotenv import load_dotenv

load_dotenv()

GOOGLE_API_KEY = os.getenv("GOOGLE_API_KEY", "")
GEMINI_MODEL = os.getenv("GEMINI_MODEL", "gemini-2.0-flash-lite")
ADZUNA_APP_ID = os.getenv("ADZUNA_APP_ID", "")
ADZUNA_APP_KEY = os.getenv("ADZUNA_APP_KEY", "")
ADZUNA_COUNTRY = os.getenv("ADZUNA_COUNTRY", "in")

ADZUNA_BASE_URL = "https://api.adzuna.com/v1/api/jobs"
REQUEST_TIMEOUT_SECONDS = 20
MAX_SEARCH_CALLS = 6
MAX_PAGES_PER_CALL = 2
RESULTS_PER_PAGE = 20
MIN_RELEVANT_POSTINGS = 30
MAX_BROADEN_RETRIES = 2
MAX_CLARIFY_ROUNDS = 2
TARGET_POSTINGS = 200
MAX_TARGET_POSTINGS = 300
BATCH_SIZE = 40
BATCH_CONCURRENCY = 3

# Outlook thresholds
HARD_TO_FILL_OLD_SHARE = 0.40
COMPETITIVE_EMPLOYER_COUNT = 30
HARD_TO_FILL_LOOKBACK_DAYS = 60

# Confidence thresholds
CONFIDENCE_HIGH_MIN = 30
CONFIDENCE_MEDIUM_MIN = 10
MIN_DISCLOSED_SALARIES = 5

# Currency conversion (configurable; state in run notes when used)
USD_TO_INR = 83.0
