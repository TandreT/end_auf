import asyncio
import os
import random
from typing import Dict, List, Optional, Any
import trafilatura  # type: ignore
import httpx  # type: ignore
from bs4 import BeautifulSoup  # type: ignore
from googlenewsdecoder import new_decoderv1  # type: ignore
from playwright.async_api import async_playwright, BrowserContext, Page  # type: ignore
from config import config, MASTER_PROFILE_DIR  # type: ignore
from utils import log, retry, clean_text, humanize_behavior  # type: ignore
from state import State  # type: ignore
from browser_factory import create_stealth_context # type: ignore

# ─── Google News Topic IDs ────────────────────────────
GOOGLE_NEWS_TOPIC_IDS = {
    "NATION":      "CAAqIggKIhxDQkFTRHdvSkwyMHZNRFZxYUdjU0FtVnVLQUFQAQ",
    "WORLD":       "CAAqJggKIiBDQkFTRWdvSUwyMHZNRFZ4ZERBU0FtVnVHZ0pWVXlnQVAB",
    "POLITICS":    "CAAqIQgKIhtDQkFTRGdvSUwyMHZNRFZ4ZERBU0FtVnVLQUFQAQ",
    "TECHNOLOGY":  "CAAqJggKIiBDQkFTRWdvSUwyMHZNRGRqTVhZU0FtVnVHZ0pWVXlnQVAB",
    "BUSINESS":    "CAAqJggKIiBDQkFTRWdvSUwyMHZNRGx6TVdZU0FtVnVHZ0pWVXlnQVAB",
    "SPORTS":      "CAAqJggKIiBDQkFTRFp1ZEdvU0FtVnVHZ0pWVXlnQVAB",
    "SCIENCE":     "CAAqJggKIiBDQkFTRWdvSUwyMHZNRFp0Y1RjU0FtVnVHZ0pWVXlnQVAB",
    "HEALTH":      "CAAqIQgKIhtDQkFTRGdvSUwyMHZNR3QwTlRFU0FtVnVLQUFQAQ",
    "ENTERTAINMENT": "CAAqJggKIiBDQkFTRWdvSUwyMHZNREpxYW5RU0FtVnVHZ0pWVXlnQVAB",
}

async def _create_browser(pw: Any) -> BrowserContext:
    return await create_stealth_context(pw, MASTER_PROFILE_DIR)

async def handle_popups(page: Page) -> None:
    try:
        accept_keywords = ["Accept All", "Accept Cookies", "Agree", "OK", "Close", "I agree", "Got it"]
        for kw in accept_keywords:
            try:
                btns = await page.query_selector_all(f"button:has-text('{kw}'), a:has-text('{kw}'), span:has-text('{kw}')")
                for b in btns:
                    if await b.is_visible(): 
                        await b.click()
                        await asyncio.sleep(0.5)
            except: continue
    except: pass

async def _extract_article(page: Page) -> Optional[Dict[str, Any]]:
    try:
        title = await page.title()
        html_content = await page.content()
        
        extracted_text = trafilatura.extract(
            html_content, 
            include_images=False, 
            include_links=False, 
            favor_precision=True
        )
        
        featured_image = None
        metadata = trafilatura.extract_metadata(html_content)
        if metadata and metadata.image:
            featured_image = metadata.image
        
        if not featured_image:
            el = await page.query_selector("meta[property='og:image']")
            if el: featured_image = await el.get_attribute("content")

        if not extracted_text or len(extracted_text) < 500:
            paragraphs = await page.query_selector_all("p")
            text_parts = [await p.inner_text() for p in paragraphs if len(await p.inner_text()) > 20]
            extracted_text = "\n\n".join(text_parts)

        if not extracted_text or len(extracted_text) < 500:
            return None

        return {
            "title": title.strip(),
            "body": extracted_text.strip(),
            "featured_image": featured_image,
            "source_url": page.url
        }
    except Exception as e:
        log.error(f"Extraction error: {e}")
        return None

async def get_article_candidates(google_topic: str, state: State, rss_url: Optional[str] = None) -> List[Dict[str, str]]:
    if not rss_url:
        topic_id = GOOGLE_NEWS_TOPIC_IDS.get(google_topic.upper(), "CAAqIggKIhxDQkFTRHdvSkwyMHZNRFZxYUdjU0FtVnVLQUFQAQ")
        rss_url = f"https://news.google.com/rss/topics/{topic_id}?hl={config.SCRAPER_LANG}&gl={config.SCRAPER_REGION}&ceid={config.SCRAPER_CEID}"
    
    try:
        # Pass proxy to httpx if configured
        proxies = None
        if config.PROXY and config.PROXY.get("server"):
            p = config.PROXY
            auth = f"{p['username']}:{p['password']}@" if p.get("username") else ""
            proxies = f"http://{auth}{p['server'].replace('http://', '').replace('https://', '')}"

        async with httpx.AsyncClient(timeout=25.0, follow_redirects=True, proxy=proxies) as client:
            resp = await client.get(rss_url, headers={"User-Agent": config.USER_AGENT})
            soup = BeautifulSoup(resp.text, "xml")
            items = soup.find_all("item", limit=15)
            results = []
            for item in items:
                try:
                    raw_link = item.link.text
                    # Google News links sometimes need better decoding
                    try:
                        decoded = new_decoderv1(raw_link)
                        url = decoded['decoded_url'] if isinstance(decoded, dict) else decoded
                    except:
                        url = raw_link # Fallback to raw if decoder fails
                    
                    if url and not state.has_been_published(url):
                        # Filter out 'live' or 'boxscore' strings which Yahoo loves to redirect to
                        if "boxscore" not in url.lower() and "live-updates" not in url.lower():
                            results.append({"url": url, "title": item.title.text})
                except: continue
            return results
    except Exception as e:
        log.error(f"RSS fetch error: {e}")
        return []

@retry(attempts=3, delay=5.0)
async def scrape_specific_article(url: str, state: State) -> Optional[Dict[str, Any]]:
    async with async_playwright() as pw:
        context = await _create_browser(pw)
        try:
            page = await context.new_page()
            
            # Set extra headers to look like a real referral from Google
            await page.set_extra_http_headers({
                "Referer": "https://www.google.com/",
                "Accept-Language": "en-US,en;q=0.9"
            })
            
            await page.goto(url, wait_until="domcontentloaded", timeout=45000)
            await asyncio.sleep(5)
            await handle_popups(page)
            await humanize_behavior(page)
            
            return await _extract_article(page)
        finally:
            await context.close()
