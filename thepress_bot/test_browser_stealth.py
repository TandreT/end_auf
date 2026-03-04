import asyncio
import os
import sys
import json
from playwright.async_api import async_playwright

# Add project root to path
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from state import State
from config import config
from playwright_stealth import Stealth

async def test_stealth():
    print("\n[STEP 1] Testing Database Connection...")
    state = State()
    session_data = state.get_session("default_session")
    
    temp_dir = os.path.join(os.path.dirname(os.path.abspath(__file__)), "temp_test_profile")
    os.makedirs(temp_dir, exist_ok=True)
    temp_session_path = os.path.join(temp_dir, "temp_session.json")

    if session_data:
        print(f"SUCCESS: Found session data in SQLite. Saving to temp file...")
        with open(temp_session_path, "w", encoding="utf-8") as f:
            json.dump(session_data, f)
    else:
        print("WARNING: No session data in SQLite yet.")

    print("\n[STEP 2] Launching Antidetect Browser (Headed mode)...")
    async with async_playwright() as pw:
        context = await pw.chromium.launch_persistent_context(
            temp_dir,
            headless=False,
            args=[
                "--disable-blink-features=AutomationControlled",
                "--no-sandbox",
                "--disable-infobars",
                "--excludeSwitches", "enable-automation",
            ],
            ignore_default_args=["--enable-automation"]
        )
        
        page = context.pages[0]
        await Stealth().apply_stealth_async(page)
        
        print("\n[STEP 3] Checking Stealth Status at sannysoft.com...")
        await page.goto("https://bot.sannysoft.com/", wait_until="domcontentloaded")
        
        print("\nCHECK THE BROWSER WINDOW:")
        print("Everything should be GREEN or 'Passed'.")
        
        await asyncio.sleep(15)
        await context.close()
        
    print("\n[FINISHED] Browser test complete.")

if __name__ == "__main__":
    asyncio.run(test_stealth())
