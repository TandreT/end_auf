"""
ThepressBot Professional Session Manager
Handles manual authentication and profile persistence.
"""
import asyncio
import os
import sys
from playwright.async_api import async_playwright

# Add current dir to path
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from config import config, AI_PROFILES_DIR, SCRAPER_PROFILES_DIR
from browser_factory import create_stealth_context

async def launch_auth_session():
    print("\n" + "="*50)
    print("   THEPRESSBOT UNIFIED SESSION MANAGER")
    print("="*50)
    print(f"[!] Target Directory: {config.MASTER_PROFILE_DIR}")
    print("\n[INFO] This browser uses the MASTER profile with high-stealth overrides.")
    print("[INFO] Log in to ALL required services here:")
    print("  - ChatGPT / Gemini")
    print("  - Google News (for better scraping)")
    print("  - HuggingFace (for FLUX images)")
    print("  - WordPress (if manual check needed)")
    
    print("\n[!] Launching Master Browser...")
    
    async with async_playwright() as pw:
        # Force headless=False for manual auth
        original_headless = config.HEADLESS_MODE
        config.HEADLESS_MODE = False
        
        try:
            context = await create_stealth_context(pw, config.MASTER_PROFILE_DIR)
            config.HEADLESS_MODE = original_headless
            
            page = await context.new_page()
            
            # Initial helpful pages
            await page.goto("https://chatgpt.com")
            
            print("\n[OK] Master Browser is open.")
            print("[OK] All cookies and sessions are saved in the MASTER profile.")
            print("[!] IMPORTANT: Close the browser window manually when you are done logging in.")
            
            # Keep alive until closed
            while True:
                try:
                    if len(context.pages) == 0: break
                except: break
                await asyncio.sleep(1)
                
            print("\n[SUCCESS] Master Session synchronized and saved.")
            
        except Exception as e:
            config.HEADLESS_MODE = original_headless
            msg = str(e)
            if "Target page, context or browser has been closed" in msg or "Browser closed" in msg:
                print("\n[OK] Session closed by user.")
            elif "is already in use" in msg:
                print("\n[ERROR] This profile is currently in use by the Bot!")
                print("[ERROR] Please STOP the bot before managing sessions.")
            else:
                print(f"\n[ERROR] {e}")

if __name__ == "__main__":
    try:
        asyncio.run(launch_auth_session())
    except KeyboardInterrupt:
        print("\n[!] Process aborted.")
