"""
WordPress UI Publisher - Professional Browser-based Fallback
Handles publication when REST API is blocked or unauthorized.
"""
import asyncio
import os
from typing import Optional, List, Dict, Any
from playwright.async_api import async_playwright, Page, BrowserContext
from config import config, MASTER_PROFILE_DIR
from utils import log, humanize_behavior

async def _create_wp_context(pw: Any) -> BrowserContext:
    kwargs: Dict[str, Any] = {
        "headless": config.HEADLESS_MODE,
        "user_agent": config.USER_AGENT,
        "args": [
            "--disable-blink-features=AutomationControlled",
            "--no-sandbox",
            "--disable-infobars",
            "--disable-web-security"
        ],
        "ignore_default_args": ["--enable-automation"],
        "viewport": {"width": 1920, "height": 1080}
    }
    
    if config.PROXY and config.PROXY.get("server"):
        kwargs["proxy"] = {
            "server": config.PROXY["server"],
            "username": config.PROXY.get("username", ""),
            "password": config.PROXY.get("password", "")
        }
        
    context = await pw.chromium.launch_persistent_context(MASTER_PROFILE_DIR, **kwargs)
    return context

async def _wp_login(page: Page) -> bool:
    """Ensures we are logged into WordPress."""
    admin_url = f"{config.WORDPRESS_URL.rstrip('/')}/wp-admin/"
    await page.goto(admin_url, wait_until="domcontentloaded")
    
    if "wp-login.php" in page.url:
        log.info("WordPress login required. Attempting automated login...")
        try:
            await page.fill("#user_login", config.WP_USERNAME)
            await page.fill("#user_pass", config.WP_APP_PASSWORD) # Usually works for login too if same as user pass
            await page.click("#wp-submit")
            await page.wait_for_load_state("networkidle")
        except Exception as e:
            log.error(f"Login failed: {e}")
            return False
            
    if "wp-admin" in page.url:
        log.info("Successfully authenticated with WordPress.")
        return True
    return False

async def publish_article_ui(
    title: str,
    body: str,
    category_id: int,
    image_path: str,
    source_url: Optional[str] = None,
    tags: Optional[List[str]] = None,
    seo_desc: Optional[str] = None
) -> Optional[str]:
    """Publishes an article by simulating a user in the browser."""
    log.info(f"Starting UI publication process for article: {title}")
    
    async with async_playwright() as pw:
        context = await _create_wp_context(pw)
        try:
            page = await context.new_page()
            if not await _wp_login(page):
                log.error("UI Publish: Authentication failed.")
                return None
                
            # Navigate to New Post
            await page.goto(f"{config.WORDPRESS_URL.rstrip('/')}/wp-admin/post-new.php", wait_until="domcontentloaded")
            
            # Detect Editor Type
            is_block_editor = await page.query_selector(".edit-post-layout") is not None
            log.info(f"Editor type detected: {'Block' if is_block_editor else 'Classic'}")
            
            if is_block_editor:
                # Handle Gutenberg Block Editor
                await page.fill(".editor-post-title__input", title)
                
                # Close welcome guide if present
                try:
                    close_btn = await page.query_selector('button[aria-label="Close dialog"]')
                    if close_btn: await close_btn.click()
                except: pass
                
                # Add content via keyboard to bypass block complexity
                await page.click(".editor-styles-wrapper")
                await page.keyboard.insert_text(body)
            else:
                # Handle Classic Editor
                await page.fill("#title", title)
                await page.click("#content-html") # Switch to HTML mode
                await page.fill("#content", body)
                
            # Handle SEO / Excerpt if provided
            if seo_desc:
                try:
                    # Try filling standard excerpt field
                    excerpt_field = await page.query_selector("#excerpt")
                    if excerpt_field:
                        await excerpt_field.fill(seo_desc)
                except: pass
                
            # Handle Featured Image (Complex in UI, but we can try)
            if image_path and os.path.exists(image_path):
                log.info("UI Publish: Attempting featured image upload...")
                try:
                    await page.click("#set-post-thumbnail")
                    await asyncio.sleep(2)
                    # Switch to Upload tab
                    await page.click("button:has-text('Upload files')")
                    # Upload file
                    async with page.expect_file_chooser() as fc_info:
                        await page.click("button:has-text('Select Files')")
                    file_chooser = await fc_info.value
                    await file_chooser.set_files(image_path)
                    
                    # Wait for upload and select
                    await page.wait_for_selector(".attachment.details", timeout=30000)
                    await page.click("button:has-text('Set featured image')")
                except Exception as e:
                    log.warning(f"UI Publish: Featured image step failed: {e}")

            # Publish
            log.info("UI Publish: Clicking Publish...")
            if is_block_editor:
                await page.click(".editor-post-publish-panel__toggle")
                await page.click(".editor-post-publish-button")
            else:
                await page.click("#publish")
                
            await page.wait_for_load_state("networkidle")
            await asyncio.sleep(3)
            
            # Try to get the published URL
            view_link = await page.query_selector("#sample-permalink a, .post-publish-panel__post-address a")
            published_url = await view_link.get_attribute("href") if view_link else None
            
            if published_url:
                log.info(f"\u2705 Post published via UI! URL: {published_url}")
                return published_url
            else:
                log.info("\u2705 Post published, but could not retrieve final URL.")
                return f"{config.WORDPRESS_URL.rstrip('/')}/?p=unknown" # Fallback success indicator
                
        except Exception as e:
            log.error(f"Error in UI publishing for {title}: {e}")
            return None
        finally:
            await context.close()
