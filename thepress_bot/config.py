import os
import json
from typing import Dict, Any

# Environment variables for multi-instance support
INSTANCE_NAME = os.environ.get("BOT_INSTANCE_NAME", "")
BASE_DIR = os.path.dirname(os.path.abspath(__file__))

def get_paths():
    """Helper to get current paths based on environment."""
    instance_name = os.environ.get("BOT_INSTANCE_NAME", "")
    base_dir = os.path.dirname(os.path.abspath(__file__))
    root_dir = os.path.dirname(base_dir)
    
    if instance_name:
        instance_dir = os.path.join(root_dir, "instances", instance_name)
        os.makedirs(os.path.join(instance_dir, "config"), exist_ok=True)
        os.makedirs(os.path.join(instance_dir, "data"), exist_ok=True)
        os.makedirs(os.path.join(instance_dir, "logs"), exist_ok=True)
        os.makedirs(os.path.join(instance_dir, "static", "uploads"), exist_ok=True)
        os.makedirs(os.path.join(instance_dir, "browser"), exist_ok=True)
        
        return {
            "log": os.path.join(instance_dir, "logs", "bot.log"),
            "settings": os.path.join(instance_dir, "config", "settings.json"),
            "uploads": os.path.join(instance_dir, "static", "uploads"),
            "browser": os.path.join(instance_dir, "browser", "master_session"),
            "instance_name": instance_name
        }
    else:
        return {
            "log": os.path.join(base_dir, "bot.log"),
            "settings": os.path.join(base_dir, "settings.json"),
            "uploads": os.path.join(base_dir, "static", "uploads"),
            "browser": os.path.join(base_dir, "browser_profiles", "master_session"),
            "instance_name": ""
        }

class Config:
    def __init__(self):
        # Identity
        self.PROXY: Dict[str, str] = {}
        
        # WordPress
        self.WORDPRESS_URL: str = ""
        self.WP_USERNAME: str = ""
        self.WP_APP_PASSWORD: str = ""
        
        # AI & Scraping
        self.AI_TOOL: str = "chatgpt"
        self.TOPICS: list = []
        self.SCRAPER_LANG: str = "en-US"
        self.SCRAPER_REGION: str = "US"
        self.SCRAPER_CEID: str = "US:en"
        
        # Prompts
        self.PROMPT_TITLE: str = ""
        self.PROMPT_ARTICLE: str = ""
        self.PROMPT_SEO: str = ""
        self.PROMPT_FACT_CHECK: str = ""
        self.PROMPT_FLUX: str = "Remove all logos and text. Preserve every detail of the image exactly as it is. Enhance and upscale the image quality to the maximum possible level."
        
        # Bot Settings
        self.RUN_INTERVAL_HOURS: int = 1
        self.RUN_INTERVAL_MINUTES: int = 0
        self.HEADLESS_MODE: bool = False
        self.AUTO_PUBLISH: bool = True
        
        # Advanced
        self.SIMILARITY_THRESHOLD: float = 0.7
        self.MIN_ARTICLE_LEN: int = 500
        self.IMAGE_CROP_PCT: int = 5
        self.USER_AGENT: str = "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/122.0.0.0 Safari/537.36"
        
        self.refresh()

    def _load_from_disk(self):
        paths = get_paths()
        if not os.path.exists(paths["settings"]): return {}
        try:
            with open(paths["settings"], "r", encoding="utf-8") as f:
                return json.load(f)
        except: return {}

    def refresh(self):
        paths = get_paths()
        self.LOG_FILE = paths["log"]
        self.SETTINGS_FILE = paths["settings"]
        self.UPLOADS_DIR = paths["uploads"]
        self.MASTER_PROFILE_DIR = paths["browser"]
        self.AI_PROFILES_DIR = paths["browser"]
        self.SCRAPER_PROFILES_DIR = paths["browser"]
        self.INSTANCE_NAME = paths["instance_name"]
        
        os.makedirs(self.UPLOADS_DIR, exist_ok=True)
        
        data: Dict[str, Any] = self._load_from_disk()
        
        self.PROXY = data.get("proxy", {})
        
        wp: Dict[str, Any] = data.get("wordpress", {})
        self.WORDPRESS_URL = str(wp.get("url", ""))
        self.WP_USERNAME = str(wp.get("username", ""))
        self.WP_APP_PASSWORD = str(wp.get("app_password", ""))
        
        ai: Dict[str, Any] = data.get("ai", {})
        self.AI_TOOL = str(ai.get("tool", "chatgpt"))
        
        self.TOPICS = data.get("topics", [])
        
        sc: Dict[str, Any] = data.get("scraper_settings", {})
        self.SCRAPER_LANG = str(sc.get("hl", "en-US"))
        self.SCRAPER_REGION = str(sc.get("gl", "US"))
        self.SCRAPER_CEID = str(sc.get("ceid", "US:en"))
        
        pr: Dict[str, Any] = data.get("prompts", {})
        self.PROMPT_TITLE = str(pr.get("title", ""))
        self.PROMPT_ARTICLE = str(pr.get("article", ""))
        self.PROMPT_SEO = str(pr.get("seo", ""))
        self.PROMPT_FACT_CHECK = str(pr.get("fact_check", ""))
        self.PROMPT_FLUX = str(pr.get("flux", "Remove all logos and text. Preserve every detail of the image exactly as it is. Enhance and upscale the image quality to the maximum possible level."))
        
        bot: Dict[str, Any] = data.get("bot", {})
        self.RUN_INTERVAL_HOURS = int(bot.get("run_interval_hours", 1))
        self.RUN_INTERVAL_MINUTES = int(bot.get("run_interval_minutes", 0))
        self.HEADLESS_MODE = bool(bot.get("headless_mode", False))
        self.AUTO_PUBLISH = bool(bot.get("auto_publish", True))
        
        adv: Dict[str, Any] = data.get("advanced", {})
        self.SIMILARITY_THRESHOLD = float(adv.get("similarity_threshold", 0.7))
        self.MIN_ARTICLE_LEN = int(adv.get("min_article_len", 500))
        self.IMAGE_CROP_PCT = int(adv.get("image_crop_pct", 5))

config = Config()

# ─── Module-level constants (imported by other modules) ───────────────
GEMINI_URL = "https://gemini.google.com/app"
CHATGPT_URL = "https://chatgpt.com"

# Path aliases — point to the config instance attributes
MASTER_PROFILE_DIR = config.MASTER_PROFILE_DIR
UPLOADS_DIR = config.UPLOADS_DIR
AI_PROFILES_DIR = config.AI_PROFILES_DIR
SCRAPER_PROFILES_DIR = config.SCRAPER_PROFILES_DIR

def refresh_config():
    global MASTER_PROFILE_DIR, UPLOADS_DIR, AI_PROFILES_DIR, SCRAPER_PROFILES_DIR
    config.refresh()
    # Sync module-level path aliases after refresh
    MASTER_PROFILE_DIR = config.MASTER_PROFILE_DIR
    UPLOADS_DIR = config.UPLOADS_DIR
    AI_PROFILES_DIR = config.AI_PROFILES_DIR
    SCRAPER_PROFILES_DIR = config.SCRAPER_PROFILES_DIR
