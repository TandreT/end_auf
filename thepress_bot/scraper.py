import asyncio
import os
import trafilatura
from typing import Dict, List, Optional, Any
import httpx
from bs4 import BeautifulSoup
from googlenewsdecoder import new_decoderv1
from playwright.async_api import async_playwright, BrowserContext, Page
from config import config, SCRAPER_PROFILES_DIR
from utils import log, retry, clean_text, humanize_behavior
from state import State

# ─── Google News Topic IDs (section-based) ────────────
GOOGLE_NEWS_TOPIC_IDS = {
    "NATION":      "CAAqIggKIhxDQkFTRHdvSkwyMHZNRFZxYUdjU0FtVnVLQUFQAQ",
    "WORLD":       "CAAqJggKIiBDQkFTRWdvSUwyMHZNRFZ4ZERBU0FtVnVHZ0pWVXlnQVAB",
    "POLITICS":    "CAAqIQgKIhtDQkFTRGdvSUwyMHZNRFZ4ZERBU0FtVnVLQUFQAQ",
    "TECHNOLOGY":  "CAAqJggKIiBDQkFTRWdvSUwyMHZNRGRqTVhZU0FtVnVHZ0pWVXlnQVAB",
    "BUSINESS":    "CAAqJggKIiBDQkFTRWdvSUwyMHZNRGx6TVdZU0FtVnVHZ0pWVXlnQVAB",
    "SPORTS":      "CAAqJggKIiBDQkFTRWdvSUwyMHZNRFp1ZEdvU0FtVnVHZ0pWVXlnQVAB",
    "SCIENCE":     "CAAqJggKIiBDQkFTRWdvSUwyMHZNRFp0Y1RjU0FtVnVHZ0pWVXlnQVAB",
    "HEALTH":      "CAAqIQgKIhtDQkFTRGdvSUwyMHZNR3QwTlRFU0FtVnVLQUFQAQ",
    "ENTERTAINMENT": "CAAqJggKIiBDQkFTRWdvSUwyMHZNREpxYW5RU0FtVnVHZ0pWVXlnQVAB",
}

async def _create_browser(pw: Any) -> BrowserContext:
    """Enterprise-grade persistent context for scraper."""
    return await pw.chromium.launch_persistent_context(
        SCRAPER_PROFILES_DIR,
        headless=config.HEADLESS_MODE,
        args=["--disable-blink-features=AutomationControlled", "--no-sandbox"],
        user_agent=config.USER_AGENT,
        viewport={"width": 1366, "height": 768},
        ignore_default_args=["--enable-automation"]
    )

async def handle_popups(page: Page) -> None:
    try:
        # 1. Proactively hide common popup elements via CSS
        await page.add_style_tag(content="""
            [class*="cookie"], [id*="cookie"], 
            [class*="consent"], [id*="consent"],
            [class*="modal"], [id*="modal"],
            [class*="overlay"], [id*="overlay"],
            .tp-modal, .tp-backdrop, .cmp-container { 
                display: none !important; 
                visibility: hidden !important; 
                opacity: 0 !important; 
                pointer-events: none !important;
            }
            body, html { 
                overflow: auto !important; 
                position: static !important; 
            }
        """)

        # 2. Click common "Accept" buttons if they are still functional in the background
        keywords = ["Accept All", "Accept Cookies", "Agree", "Allow all", "I accept", "Consent", "I agree", "OK"]
        for kw in keywords:
            try:
                btns = await page.query_selector_all(f"button:has-text('{kw}'), a:has-text('{kw}')")
                for b in btns:
                    if await b.is_visible(): 
                        await b.click()
                        await asyncio.sleep(0.3)
            except: continue
        
        # 3. Final JavaScript cleanup to force-enable interaction
        await page.evaluate('''() => {
            const fix = () => {
                document.body.style.setProperty('overflow', 'auto', 'important');
                document.documentElement.style.setProperty('overflow', 'auto', 'important');
                document.body.style.setProperty('position', 'static', 'important');
                
                // Remove elements that might be blocking the view
                const bad = '[class*="modal"],[id*="modal"],[class*="overlay"],[id*="overlay"],[class*="cookie"],[id*="cookie"]';
                document.querySelectorAll(bad).forEach(el => {
                    const style = window.getComputedStyle(el);
                    if (style.position === 'fixed' || style.position === 'absolute') {
                        el.remove();
                    }
                });
            };
            fix();
            setTimeout(fix, 1000); // Run again after a second
        }''')
    except: pass

async def _extract_article(page: Page) -> Optional[Dict[str, Any]]:
    try:
        html = await page.content()
        # Use trafilatura for clean extraction
        downloaded = trafilatura.extract(html, 
                                        include_comments=False, 
                                        include_tables=False, 
                                        include_links=False,
                                        favor_precision=True)
        
        if not downloaded or len(downloaded) < config.MIN_ARTICLE_LEN:
            log.warning(f"Trafilatura failed or text too short ({len(downloaded) if downloaded else 0}). Falling back to manual.")
            # Fallback to BeautifulSoup logic if Trafilatura fails
            soup = BeautifulSoup(html, "html.parser")
            body = clean_text(str(soup))
        else:
            body = downloaded

        # Better Title Extraction: Try to get H1 first, then fallback to page.title()
        title = await page.inner_text("h1") if await page.query_selector("h1") else await page.title()
        # Clean title from common suffixes like "| CNN" or "- BBC News"
        title = title.split(' | ')[0].split(' - ')[0].split(' — ')[0].strip()

        # Featured Image Detection
        featured_image = None
        for meta_sel in ["meta[property='og:image']", "meta[name='twitter:image']", "link[rel='image_src']"]:
            try:
                el = await page.query_selector(meta_sel)
                if el:
                    content = await el.get_attribute("content") or await el.get_attribute("href")
                    if content and content.startswith("http"):
                        featured_image = content
                        break
            except: continue

        if not featured_image:
            # Try to find the largest image in the article
            images = await page.query_selector_all("article img, .post-content img, .article-body img")
            if images:
                featured_image = await images[0].get_attribute("src")

        return {
            "title": title,
            "body": body,
            "featured_image": featured_image,
            "source_url": page.url
        }
    except Exception as e:
        log.error(f"Extraction error: {e}")
        return None

async def get_article_candidates(google_topic: str, state: State, rss_url: Optional[str] = None) -> List[Dict[str, str]]:
    if not rss_url:
        from scraper import GOOGLE_NEWS_TOPIC_IDS
        topic_id = GOOGLE_NEWS_TOPIC_IDS.get(google_topic.upper())
        if topic_id:
            rss_url = f"https://news.google.com/rss/topics/{topic_id}?hl={config.SCRAPER_LANG}&gl={config.SCRAPER_REGION}&ceid={config.SCRAPER_CEID}"
        else:
            rss_url = f"https://news.google.com/rss/search?q={google_topic}&hl={config.SCRAPER_LANG}&gl={config.SCRAPER_REGION}&ceid={config.SCRAPER_CEID}"
    
    print(f"[DEBUG] RSS URL: {rss_url}")
    try:
        async with httpx.AsyncClient(timeout=25.0, follow_redirects=True) as client:
            resp = await client.get(rss_url, headers={"User-Agent": config.USER_AGENT})
            print(f"[DEBUG] Status Code: {resp.status_code}")
            soup = BeautifulSoup(resp.text, "xml")
            items = soup.find_all("item", limit=15)
            print(f"[DEBUG] Found {len(items)} items in RSS.")
            results = []
            for item in items:
                try:
                    decoded = new_decoderv1(item.link.text)
                    url = None
                    if isinstance(decoded, dict) and decoded.get('status'):
                        url = decoded['decoded_url']
                    elif isinstance(decoded, str):
                        url = decoded
                    
                    if url:
                        # Professional Filter: Skip Live blogs, privacy policies, and non-article pages
                        unwanted = ["/live/", "/live-updates", "latest-news-updates", "/privacy-policy", "/terms-and-conditions", "/video-"]
                        if any(x in url.lower() for x in unwanted):
                            print(f"[DEBUG] Skipping unwanted URL type: {url}")
                            continue
                            
                        if not state.has_been_published(url):
                            results.append({"url": url, "title": item.title.text})
                except Exception as e:
                    print(f"[DEBUG] Decode error: {e}")
            return results
    except Exception as e:
        print(f"[DEBUG] Request error: {e}")
        return []

@retry(attempts=3, delay=5.0)
async def scrape_specific_article(url: str, state: State) -> Optional[Dict[str, Any]]:
    async with async_playwright() as pw:
        context = None
        try:
            context = await _create_browser(pw)
            page = await context.new_page()
            await page.goto(url, wait_until="domcontentloaded", timeout=45000)
            await asyncio.sleep(2)
            await handle_popups(page)
            await humanize_behavior(page)
            return await _extract_article(page)
        finally:
            if context: await context.close()
