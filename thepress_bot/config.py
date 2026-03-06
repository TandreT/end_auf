import os
from dotenv import load_dotenv
from paths import (
    BASE_DIR, LOG_FILE, SETTINGS_FILE, SESSION_FILE, 
    TEMP_IMAGE_PATH, UPLOADS_DIR, AI_PROFILES_DIR, 
    SCRAPER_PROFILES_DIR
)

# Load environment variables from .env
load_dotenv()

GEMINI_URL = "https://gemini.google.com/app"
CHATGPT_URL = "https://chatgpt.com/"

class Config:
    def __init__(self):
        # We'll set defaults first to avoid errors during init
        self.GEMINI_API_KEY = os.getenv("GEMINI_API_KEY", "")
        self.MIN_ARTICLE_LEN = 600
        self.RUN_INTERVAL_HOURS = 1
        self.RUN_INTERVAL_MINUTES = 0
        self.HEADLESS_MODE = False
        self.SCRAPER_LANG = "en-US"
        self.SCRAPER_REGION = "US"
        self.SCRAPER_CEID = "US:en"

        self.AI_TOOL = "gemini"
        self.AUTO_PUBLISH = True

        self.WORDPRESS_URL = os.getenv("WORDPRESS_URL", "")
        self.WP_USERNAME = os.getenv("WP_USERNAME", "")
        self.WP_APP_PASSWORD = os.getenv("WP_APP_PASSWORD", "")

        self.PROMPT_ARTICLE = """Rewrite the following article to be unique and engaging.
Original Title: {original_title}
Original Content: {original_body}"""
        self.PROMPT_TITLE = "Create a catchy SEO-friendly title."
        self.PROMPT_SEO = "Create an SEO description and a list of 5 tags."
        self.PROMPT_FACT_CHECK = """Please fact check this rewritten article against the original one.
Original: {original_body}
Rewritten: {rewritten_body}"""

        self.refresh()

    def refresh(self):
        try:
            from db.manager import db
            self.GEMINI_API_KEY = os.getenv("GEMINI_API_KEY", db.get_setting("gemini_api_key", self.GEMINI_API_KEY))
            self.RUN_INTERVAL_HOURS = int(db.get_setting("run_interval_hours", self.RUN_INTERVAL_HOURS))
            self.RUN_INTERVAL_MINUTES = int(db.get_setting("run_interval_minutes", self.RUN_INTERVAL_MINUTES))
            self.HEADLESS_MODE = bool(db.get_setting("headless_mode", self.HEADLESS_MODE))
            self.MIN_ARTICLE_LEN = int(db.get_setting("min_article_len", self.MIN_ARTICLE_LEN))

            # Missing fields loaded dynamically
            self.WORDPRESS_URL = db.get_setting("wp_url", self.WORDPRESS_URL)
            self.WP_USERNAME = db.get_setting("wp_username", self.WP_USERNAME)
            self.WP_APP_PASSWORD = db.get_setting("wp_app_password", self.WP_APP_PASSWORD)

            self.AI_TOOL = db.get_setting("ai_tool", self.AI_TOOL)
            self.AUTO_PUBLISH = bool(db.get_setting("auto_publish", self.AUTO_PUBLISH))
            self.PROMPT_ARTICLE = db.get_setting("prompt_article", self.PROMPT_ARTICLE)
            self.PROMPT_TITLE = db.get_setting("prompt_title", self.PROMPT_TITLE)
            self.PROMPT_SEO = db.get_setting("prompt_seo", self.PROMPT_SEO)
            self.PROMPT_FACT_CHECK = db.get_setting("prompt_fact_check", self.PROMPT_FACT_CHECK)
        except Exception:
            # Fallback if DB is not ready
            pass

config = Config()

def refresh_config():
    config.refresh()
