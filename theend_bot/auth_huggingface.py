import asyncio
from playwright.async_api import async_playwright
from config import SCRAPER_PROFILES_DIR

async def auth():
    async with async_playwright() as p:
        # We launch the browser in non-headless mode so you can login manually
        context = await p.chromium.launch_persistent_context(
            SCRAPER_PROFILES_DIR,
            headless=False,
            args=["--disable-blink-features=AutomationControlled"]
        )
        page = await context.new_page()
        
        print("Opening Hugging Face...")
        await page.goto("https://huggingface.co/login")
        
        print("PLEASE LOGIN MANUALLY AND ACCEPT FLUX.2 TERMS.")
        print("Navigate to: https://huggingface.co/spaces/black-forest-labs/FLUX.2-klein-9B")
        print("Wait until you can see the interface, then come back here.")
        
        # Wait for user to finish (you have 5 minutes)
        try:
            await page.wait_for_timeout(300000)
        except:
            pass
            
        await context.close()
        print("Session saved. You can now close this and run the bot.")

if __name__ == "__main__":
    asyncio.run(auth())
