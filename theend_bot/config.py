import os
import json
import sqlite3

# Absolute Path Constants
BASE_DIR = os.path.dirname(os.path.abspath(__file__))
DB_PATH = os.path.join(BASE_DIR, "bot_data.db")
LOG_FILE = os.path.join(BASE_DIR, "bot.log")
TEMP_IMAGE_PATH = os.path.join(BASE_DIR, "static", "temp_image.jpg")
UPLOADS_DIR = os.path.join(BASE_DIR, "static", "uploads")

if not os.path.exists(UPLOADS_DIR):
    os.makedirs(UPLOADS_DIR, exist_ok=True)

# Correct paths to user data directories (they are in the root of theend_bot)
AI_PROFILES_DIR = os.path.join(BASE_DIR, "user_data_ai")
SCRAPER_PROFILES_DIR = os.path.join(BASE_DIR, "user_data_scraper")

GEMINI_URL = "https://gemini.google.com"
CHATGPT_URL = "https://chatgpt.com"
USER_AGENT = "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/122.0.0.0 Safari/537.36"

class Config:
    WORDPRESS_URL: str = ""
    WP_USERNAME: str = ""
    WP_APP_PASSWORD: str = ""
    AI_TOOL: str = ""
    TOPICS: list = []
    SCRAPER_LANG: str = ""
    SCRAPER_REGION: str = ""
    SCRAPER_CEID: str = ""
    RUN_INTERVAL_MINUTES: int = 60
    RUN_INTERVAL_HOURS: int = 1
    AUTO_PUBLISH: bool = False
    HEADLESS_MODE: bool = False
    PROMPT_TITLE: str = ""
    PROMPT_ARTICLE: str = ""
    PROMPT_SEO: str = ""
    PROMPT_FACT_CHECK: str = ""
    SIMILARITY_THRESHOLD: float = 0.7
    MIN_ARTICLE_LEN: int = 600
    USER_AGENT: str = ""
    IMAGE_CROP_PCT: int = 5

    def __init__(self):
        self.refresh()

    def _get_setting(self, cursor, key, default):
        try:
            cursor.execute("SELECT value FROM settings WHERE key = ?", (key,))
            res = cursor.fetchone()
            return res[0] if res else default
        except:
            return default

    def refresh(self):
        if not os.path.exists(DB_PATH):
            # Default values if DB doesn't exist yet
            self.WORDPRESS_URL = ""
            self.WP_USERNAME = ""
            self.WP_APP_PASSWORD = ""
            self.AI_TOOL = "chatgpt"
            self.TOPICS = []
            self.SCRAPER_LANG = "en-US"
            self.RUN_INTERVAL_MINUTES = 60
            self.AUTO_PUBLISH = True
            self.MIN_ARTICLE_LEN = 600
            self.SIMILARITY_THRESHOLD = 0.7
            self.USER_AGENT = USER_AGENT
            self.IMAGE_CROP_PCT = 5
            return

        try:
            conn = sqlite3.connect(DB_PATH)
            cursor = conn.cursor()
            
            # Load Simple Settings
            self.WORDPRESS_URL = self._get_setting(cursor, "wp_url", "")
            self.WP_USERNAME = self._get_setting(cursor, "wp_user", "")
            self.WP_APP_PASSWORD = self._get_setting(cursor, "wp_pass", "")
            self.AI_TOOL = self._get_setting(cursor, "ai_tool", "chatgpt")
            
            # Load Scraper Settings
            self.SCRAPER_LANG = self._get_setting(cursor, "scraper_hl", "en-US")
            self.SCRAPER_REGION = self._get_setting(cursor, "scraper_gl", "US")
            self.SCRAPER_CEID = self._get_setting(cursor, "scraper_ceid", "US:en")
            
            # Load Bot Settings
            self.RUN_INTERVAL_MINUTES = int(self._get_setting(cursor, "interval_min", 60))
            self.RUN_INTERVAL_HOURS = max(1, self.RUN_INTERVAL_MINUTES // 60)
            self.AUTO_PUBLISH = self._get_setting(cursor, "auto_publish", "1") == "1"
            self.HEADLESS_MODE = self._get_setting(cursor, "headless_mode", "0") == "1"
            
            # Prompts
            self.PROMPT_TITLE = self._get_setting(cursor, "prompt_title", "")
            self.PROMPT_ARTICLE = self._get_setting(cursor, "prompt_article", "")
            self.PROMPT_SEO = self._get_setting(cursor, "prompt_seo", "")
            self.PROMPT_FACT_CHECK = self._get_setting(cursor, "prompt_fact_check", "")
            
            # Advanced
            self.SIMILARITY_THRESHOLD = float(self._get_setting(cursor, "sim_threshold", 0.7))
            self.MIN_ARTICLE_LEN = int(self._get_setting(cursor, "min_len", 600))
            self.IMAGE_CROP_PCT = int(self._get_setting(cursor, "image_crop_pct", 5))
            
            # Topics
            cursor.execute("SELECT * FROM topics WHERE is_active = 1")
            self.TOPICS = [dict(zip([column[0] for column in cursor.description], row)) for row in cursor.fetchall()]

            conn.close()
        except Exception as e:
            print(f"Error refreshing config: {e}")
            
        self.USER_AGENT = USER_AGENT

config = Config()

def refresh_config():
    config.refresh()
