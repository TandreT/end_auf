import os

# Absolute Path Constants
BASE_DIR = os.path.dirname(os.path.abspath(__file__))
LOG_FILE = os.path.join(BASE_DIR, "bot.log")
SETTINGS_FILE = os.path.join(BASE_DIR, "settings.json") # Needed for config loader structure
SESSION_FILE = os.path.join(BASE_DIR, "session.json")   # Needed for config loader structure
STATE_FILE = os.path.join(BASE_DIR, "state.json")       # Needed for config loader structure
TEMP_IMAGE_PATH = os.path.join(BASE_DIR, "static", "temp_image.jpg")
UPLOADS_DIR = os.path.join(BASE_DIR, "static", "uploads")
DB_FILE = os.path.join(BASE_DIR, "bot_database.db")

# Professional Profile Paths
AI_PROFILES_DIR = os.path.join(BASE_DIR, "browser_profiles", "ai_sessions")
SCRAPER_PROFILES_DIR = os.path.join(BASE_DIR, "browser_profiles", "scraper_sessions")

# Ensure uploads directory exists
if not os.path.exists(UPLOADS_DIR):
    os.makedirs(UPLOADS_DIR, exist_ok=True)

USER_AGENT = "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/122.0.0.0 Safari/537.36"
