import os
import json

# Absolute Path Constants
BASE_DIR = os.path.dirname(os.path.abspath(__file__))
STATE_FILE = os.path.join(BASE_DIR, "state.json")
LOG_FILE = os.path.join(BASE_DIR, "bot.log")
SETTINGS_FILE = os.path.join(BASE_DIR, "settings.json")
SESSION_FILE = os.path.join(BASE_DIR, "session.json")
TEMP_IMAGE_PATH = os.path.join(BASE_DIR, "static", "temp_image.jpg")
UPLOADS_DIR = os.path.join(BASE_DIR, "static", "uploads")

# Ensure uploads directory exists
if not os.path.exists(UPLOADS_DIR):
    os.makedirs(UPLOADS_DIR, exist_ok=True)

# Professional Profile Paths
AI_PROFILES_DIR = os.path.join(BASE_DIR, "browser_profiles", "ai_sessions")
SCRAPER_PROFILES_DIR = os.path.join(BASE_DIR, "browser_profiles", "scraper_sessions")

# URLs
GEMINI_URL = "https://gemini.google.com"
CHATGPT_URL = "https://chatgpt.com"

class Config:
    def __init__(self):
        self.refresh()

    def _load_from_disk(self):
        if not os.path.exists(SETTINGS_FILE): return {}
        try:
            with open(SETTINGS_FILE, "r", encoding="utf-8") as f:
                return json.load(f)
        except: return {}

    def refresh(self):
        data = self._load_from_disk()
        
        wp = data.get("wordpress", {})
        self.WORDPRESS_URL = wp.get("url", "")
        self.WP_USERNAME = wp.get("username", "")
        self.WP_APP_PASSWORD = wp.get("app_password", "")
        
        ai = data.get("ai", {})
        self.AI_TOOL = ai.get("tool", "gemini")
        self.GEMINI_API_KEY = ai.get("gemini_api_key", "")
        
        sc = data.get("scraper_settings", {})
        self.SCRAPEDO_API_KEY = sc.get("scrapedo_api_key", "")
        self.USE_SCRAPEDO = bool(self.SCRAPEDO_API_KEY)
        self.SCRAPER_LANG = sc.get("hl", "en-US")
        self.SCRAPER_REGION = sc.get("gl", "US")
        self.SCRAPER_CEID = sc.get("ceid", "US:en")
        
        pr = data.get("prompts", {})
        self.PROMPT_TITLE = pr.get("title", "")
        self.PROMPT_ARTICLE = pr.get("article", "")
        self.PROMPT_SEO = pr.get("seo", "")
        self.PROMPT_FACT_CHECK = pr.get("fact_check", "")
        
        bot = data.get("bot", {})
        self.RUN_INTERVAL_HOURS = bot.get("run_interval_hours", 1)
        self.RUN_INTERVAL_MINUTES = bot.get("run_interval_minutes", 0)
        self.HEADLESS_MODE = bot.get("headless_mode", False)
        self.AUTO_PUBLISH = bot.get("auto_publish", True)
        
        adv = data.get("advanced", {})
        self.SIMILARITY_THRESHOLD = float(adv.get("similarity_threshold", 0.7))
        self.MIN_ARTICLE_LEN = int(adv.get("min_article_len", 600))
        self.IMAGE_CROP_PCT = int(adv.get("image_crop_pct", 5))
        
        self.USER_AGENT = "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/122.0.0.0 Safari/537.36"

config = Config()

def refresh_config():
    config.refresh()
