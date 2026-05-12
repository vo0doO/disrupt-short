import os

DATABASE_URL = "sqlite+aiosqlite:////home/user1/disrupt-short/data/disrupt.db"
JWT_SECRET = os.getenv("DISRUPT_SHORT_JWT_SECRET", "disrupt-short-demo-secret-key-2026")
JWT_ALGORITHM = "HS256"
JWT_EXPIRE_HOURS = 720
SCENARIOS_DIR = "/home/user1/disrupt-short/scenarios"
OPENROUTER_API_KEY = os.getenv("OPENROUTER_API_KEY", "")
REPORTS_DIR = "/home/user1/disrupt-short/data/reports"
STATIC_DIR = "/home/user1/disrupt-short/static"
