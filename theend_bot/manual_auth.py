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
from config import config, AI_PROFILES_DIR, SCRAPER_PROFILES_DIR, USER_AGENT

async def launch_auth_session():
    print("\n" + "="*50)
    print("   THEPRESSBOT ENTERPRISE SESSION MANAGER")
    print("="*50)
    print("1. Manage AI Session (ChatGPT/Gemini)")
    print("2. Manage Scraper Session (Google/News)")
    print("3. Manage Hugging Face Session (Flux Image Gen)")
    print("Q. Exit")
    
    choice = input("\nSelect profile to manage: ").strip().lower()
    
    if choice == '1':
        profile_path = AI_PROFILES_DIR
        target_url = "https://chatgpt.com"
        name = "AI ENGINE"
    elif choice == '2':
        profile_path = SCRAPER_PROFILES_DIR
        target_url = "https://news.google.com"
        name = "SCRAPER ENGINE"
    elif choice == '3':
        profile_path = SCRAPER_PROFILES_DIR
        target_url = "https://huggingface.co/login"
        name = "HUGGING FACE ENGINE"
    elif choice == 'q':
        return
    else:
        print("[!] Invalid choice.")
        return

    print(f"\n[!] Launching {name} profile...")
    print("[!] Directory:", profile_path)
    
    async with async_playwright() as pw:
        # Professional stealth arguments
        browser_args = [
            "--disable-blink-features=AutomationControlled",
            "--no-sandbox",
            "--disable-infobars",
            "--window-position=200,100"
        ]
        
        try:
            context = await pw.chromium.launch_persistent_context(
                profile_path,
                headless=False,
                user_agent=USER_AGENT,
                viewport={"width": 1280, "height": 900},
                args=browser_args,
                ignore_default_args=["--enable-automation"]
            )
            
            page = await context.new_page()
            
            # Additional Fingerprint protection
            await page.add_init_script("""
                Object.defineProperty(navigator, 'webdriver', {get: () => undefined});
            """)
            
            print(f"\n[OK] Browser is open. Navigate to {target_url}")
            print("[OK] Log in to your accounts (Google, OpenAI, etc.)")
            print("[OK] All data, cookies and sessions will be saved automatically.")
            print("[!] IMPORTANT: Close the browser window manually when done.")
            
            await page.goto(target_url)
            
            # Loop until browser is closed
            while True:
                try:
                    if len(context.pages) == 0:
                        break
                except:
                    break
                await asyncio.sleep(1)
                
            print(f"\n[SUCCESS] {name} session data synchronized and saved.")
            
        except Exception as e:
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
