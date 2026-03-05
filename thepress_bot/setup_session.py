"""
ThepressDe Auto-Journalist — Session Setup Utility (Auth Mode)
Allows manual login to AI and Scraper services to persist authentication states.
"""
import asyncio
import os
import sys
from playwright.async_api import async_playwright

from config import USER_AGENT, SESSION_FILE  # type: ignore

# Add project root to path for imports
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from utils import log  # type: ignore

async def setup_service_session(pw, name, dir_name, url):
    """Handles manual login for a specific service."""
    log.info(f"\n{'='*50}\nSETUP MODE: {name.upper()}\n{'='*50}")
    log.info(f"Target URL: {url}")

    user_data_dir = os.path.join(os.path.dirname(os.path.abspath(__file__)), dir_name)
    os.makedirs(user_data_dir, exist_ok=True)

    log.info(f"Using profile directory: {user_data_dir}")

    # Launch browser in visible mode for manual interaction
    context = await pw.chromium.launch_persistent_context(
        user_data_dir,
        headless=False,
        args=[
            "--disable-blink-features=AutomationControlled",
            "--no-sandbox",
        ],
        user_agent=USER_AGENT,
        viewport={"width": 1280, "height": 800},
    )

    page = await context.new_page()

    try:
        log.info(f"Opening {name}...")
        await page.goto(url, wait_until="domcontentloaded", timeout=60000)

        print(f"\nACTION REQUIRED:")
        print(f"1. Log into your {name} account in the opened browser window.")
        print(f"2. Ensure you check 'Remember Me' if available.")
        print(f"3. Navigate until you reach the main dashboard/feed.")
        print(f"4. Once fully authenticated, return here.")

        input(f"\n>>> PRESS [ENTER] TO SAVE {name.upper()} SESSION AND CONTINUE <<<\n")

        # Save storage state for programmatic access if needed
        if name == "AI":
            await context.storage_state(path=SESSION_FILE)
            log.info(f"Snapshot saved to {SESSION_FILE}")

        log.info(f"Session data successfully persisted to {dir_name}")

    except Exception as e:
        log.error(f"Error during {name} setup: {e}")
    finally:
        await context.close()

async def main():
    log.info("Starting ThePress Bot Authentication Manager...")

    # Define tasks: (Display Name, Profile Directory, Initial URL)
    tasks = [
        ("AI Services", "user_data_ai", "https://gemini.google.com"),
        ("Google News", "user_data_scraper", "https://news.google.com")
    ]

    async with async_playwright() as pw:
        for name, dir_name, url in tasks:
            await setup_service_session(pw, name, dir_name, url)

            # Ask if user wants to continue to next service or exit
            choice = input("\nSetup next service? (Y/n): ").lower()
            if choice == 'n':
                break

    log.info("\nAuthentication Manager task complete. All sessions updated.")
    log.info("You can now run the main bot in headless mode.")

if __name__ == "__main__":
    try:
        asyncio.run(main())
    except KeyboardInterrupt:
        log.info("\nSetup aborted by user.")
        sys.exit(0)
    except Exception as e:
        log.exception(f"Fatal error: {e}")
        sys.exit(1)
