import os
from pathlib import Path

CURRENT_DIR = Path(__file__).parent

DATABASE_URL = f"sqlite+aiosqlite:///{CURRENT_DIR}/data/disrupt.db"
JWT_SECRET = os.getenv("DISRUPT_SHORT_JWT_SECRET", "disrupt-short-demo-secret-key-2026")
JWT_ALGORITHM = "HS256"
JWT_EXPIRE_HOURS = 720
SCENARIOS_DIR = f"{CURRENT_DIR}/scenarios"
OPENROUTER_API_KEY = os.getenv("OPENROUTER_API_KEY", "")
REPORTS_DIR = f"{CURRENT_DIR}/data/reports"
STATIC_DIR = f"{CURRENT_DIR}/static"
