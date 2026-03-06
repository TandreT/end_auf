import asyncio
from playwright.async_api import async_playwright, BrowserContext, Playwright
from config import config, SCRAPER_PROFILES_DIR, AI_PROFILES_DIR
from utils import log

class BrowserManager:
    _playwright: Playwright = None
    _lock = asyncio.Lock()

    @classmethod
    async def get_playwright(cls) -> Playwright:
        async with cls._lock:
            if cls._playwright is None:
                log.info("Starting Global Playwright Instance...")
                cls._playwright = await async_playwright().start()
            return cls._playwright

    @classmethod
    async def create_context(cls, profile_type: str = "scraper") -> BrowserContext:
        """Creates and returns a new persistent context. You MUST close it when done."""
        pw = await cls.get_playwright()
        profile_dir = AI_PROFILES_DIR if profile_type == "ai" else SCRAPER_PROFILES_DIR
        
        log.info(f"Creating new {profile_type} Browser Context: {profile_dir}")
        context = await pw.chromium.launch_persistent_context(
            profile_dir,
            headless=config.HEADLESS_MODE,
            args=["--disable-blink-features=AutomationControlled", "--no-sandbox", "--disable-dev-shm-usage"],
            user_agent=config.USER_AGENT,
            viewport={"width": 1366, "height": 768},
            ignore_default_args=["--enable-automation"]
        )
        return context

    @classmethod
    async def stop_playwright(cls):
        async with cls._lock:
            if cls._playwright:
                log.info("Stopping Global Playwright Instance...")
                await cls._playwright.stop()
                cls._playwright = None

browser_manager = BrowserManager()
