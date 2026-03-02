import asyncio
import os
import sys
from playwright.async_api import async_playwright

# Add current dir to path
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from config import AI_PROFILES_DIR as AI_USER_DATA, USER_AGENT

async def open_login():
    print(f"\n{'='*50}")
    print("AI LOGIN MODE (Gemini & ChatGPT)")
    print(f"{'='*50}")
    print(f"Profile directory: {AI_USER_DATA}")
    
    async with async_playwright() as pw:
        context = await pw.chromium.launch_persistent_context(
            AI_USER_DATA,
            headless=False,
            args=["--disable-blink-features=AutomationControlled", "--no-sandbox"],
            user_agent=USER_AGENT,
            viewport={"width": 1280, "height": 800},
        )
        
        page = await context.new_page()
        
        print("\nOpening Gemini...")
        await page.goto("https://gemini.google.com/app", wait_until="domcontentloaded")
        
        print("\nOpening ChatGPT (in new tab)...")
        page2 = await context.new_page()
        await page2.goto("https://chatgpt.com", wait_until="domcontentloaded")
        
        print("\nINSTRUCTIONS:")
        print("1. Log into your Google/Gemini and OpenAI/ChatGPT accounts.")
        print("2. Once logged in, you can close the browser or press Enter here.")
        
        input("\n>>> Press [ENTER] to close the browser and save sessions <<<\n")
        await context.close()

if __name__ == "__main__":
    try:
        asyncio.run(open_login())
    except KeyboardInterrupt:
        pass
    except Exception as e:
        print(f"Error: {e}")
