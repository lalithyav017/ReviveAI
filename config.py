"""
ReviveAI - Configuration
-------------------------
All tunable settings live here. Everything has a safe default so the
project runs out-of-the-box with zero configuration. Add a `.env` file
(see .env.example) to override any of these.
"""

import os
from dotenv import load_dotenv

# Load variables from a local .env file if present (does nothing if absent)
load_dotenv()

BASE_DIR = os.path.dirname(os.path.abspath(__file__))


class Config:
    # --- App ---
    APP_NAME = "ReviveAI"
    SECRET_KEY = os.getenv("SECRET_KEY", "revive-ai-dev-secret-key")
    DEBUG = os.getenv("DEBUG", "True").lower() == "true"
    HOST = os.getenv("HOST", "127.0.0.1")
    PORT = int(os.getenv("PORT", "5000"))

    # --- Database (plain SQLite file, no ORM required) ---
    DB_PATH = os.getenv("DB_PATH", os.path.join(BASE_DIR, "data", "reviveai.db"))

    # --- AI / OpenAI (OPTIONAL) ---
    # If OPENAI_API_KEY is not set, ReviveAI automatically falls back to its
    # built-in rule-based message generator, so the project never crashes
    # or requires an API key to run.
    OPENAI_API_KEY = os.getenv("OPENAI_API_KEY", "").strip()
    OPENAI_MODEL = os.getenv("OPENAI_MODEL", "gpt-4o-mini")
    USE_AI_GENERATION = bool(OPENAI_API_KEY)

    # --- Email (simulated by default) ---
    # When SMTP_ENABLED is false (default), ReviveAI "sends" emails by
    # writing them to /logs/sent_emails and printing them to the console -
    # perfect for demos, no real mail server required.
    SMTP_ENABLED = os.getenv("SMTP_ENABLED", "False").lower() == "true"
    SMTP_HOST = os.getenv("SMTP_HOST", "smtp.gmail.com")
    SMTP_PORT = int(os.getenv("SMTP_PORT", "587"))
    SMTP_USER = os.getenv("SMTP_USER", "")
    SMTP_PASSWORD = os.getenv("SMTP_PASSWORD", "")
    SENDER_NAME = os.getenv("SENDER_NAME", "ReviveAI Recovery Desk")

    # --- Recovery Engine ---
    # Cadence, expressed in seconds for demo purposes. In a real deployment
    # you would use hours (e.g. 0, 86400, 259200) instead.
    RECOVERY_CADENCE_SECONDS = [
        int(x) for x in os.getenv("RECOVERY_CADENCE_SECONDS", "5,30,90").split(",")
    ]
    MAX_RECOVERY_ATTEMPTS = int(os.getenv("MAX_RECOVERY_ATTEMPTS", "3"))
    SCHEDULER_INTERVAL_SECONDS = int(os.getenv("SCHEDULER_INTERVAL_SECONDS", "5"))

    LOG_DIR = os.getenv("LOG_DIR", os.path.join(BASE_DIR, "logs"))


config = Config()
