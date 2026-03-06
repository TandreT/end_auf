import asyncio
import os
import trafilatura
from typing import Dict, List, Optional, Any
import httpx
import re
from bs4 import BeautifulSoup
from googlenewsdecoder import new_decoderv1
from playwright.async_api import async_playwright, BrowserContext, Page
from config import config, SCRAPER_PROFILES_DIR
from utils import log, retry, clean_text, humanize_behavior
from state import State

from browser_manager import browser_manager

# ────── Google News Topic IDs (section-based) ─────────────
GOOGLE_NEWS_TOPIC_IDS = {
    "NATION":      "CAAqIggKIhxDQkFTRHdvSkwyMHZNRFZxYUdjU0FtVnVLQUFQAQ",
    "WORLD":       "CAAqJggKIiBDQkFTRWdvSUwyMHZNRFZxZERBU0FtVnVHZ0pWVXlnQVAB",
    "POLITICS":    "CAAqIQgKIhtDQkFTRGdvSUwyMHZNRFZxZERBU0FtVnVLQUFQAQ",
    "TECHNOLOGY":  "CAAqJggKIiBDQkFTRWdvSUwyMHZNRGrjTVhZU0FtVnVHZ0pWVXlnQVAB",
    "BUSINESS":    "CAAqJggKIiBDQkFTRWdvSUwyMHZNRGx6TVdZU0FtVnVHZ0pWVXlnQVAB",
    "SPORTS":      "CAAqJggKIiBDQkFTRWdvSUwyMHZNRFp1ZEdvU0FtVnVHZ0pWVXlnQVAB",
    "SCIENCE":     "CAAqJggKIiBDQkFTRWdvSUwyMHZNRFp0Y1RjU0FtVnVHZ0pWVXlnQVAB",
    "HEALTH":      "CAAqIQgKIhtDQkFTRGdvSUwyMHZNR3QwTlRFU0FtVnVLQUFQAQ",
    "ENTERTAINMENT": "CAAqJggKIiBDQkFTRWdvSUwyMHZNREpxYW5RU0FtVnVHZ0pWVXlnQVAB",
}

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
        soup = BeautifulSoup(html, "html.parser")
        
        # Find all images in the article body before trafilatura cleans it
        inline_images = []
        # Target common article containers
        article_body = soup.find(["article", "main"]) or soup.find("div", class_=re.compile(r"content|body|article", re.I))
        
        if article_body:
            for img in article_body.find_all("img"):
                src = img.get("src") or img.get("data-src") or img.get("data-lazy-src")
                if src and src.startswith("http") and "spacer" not in src.lower():
                    # Check dimensions if possible or just use a placeholder
                    marker = f"[[IMG_{len(inline_images) + 1}]]"
                    inline_images.append(src)
                    # Replace image with a text marker that Trafilatura will likely keep
                    img.replace_with(soup.new_string(f"\\n\\n{marker}\\n\\n"))

        # Now extract text with trafilatura from the modified HTML
        downloaded = trafilatura.extract(str(soup), 
                                        include_comments=False, 
                                        include_tables=False, 
                                        include_links=False,
                                        favor_precision=True)
        
        if not downloaded or len(downloaded) < config.MIN_ARTICLE_LEN:
            log.warning(f"Trafilatura failed or text too short. Falling back to manual.")
            body = clean_text(str(soup))
        else:
            body = downloaded

        # Better Title Extraction
        title = await page.inner_text("h1") if await page.query_selector("h1") else await page.title()
        title = title.split(' | ')[0].split(' - ')[0].split(' — ')[0].strip()

        # Featured Image
        featured_image = None
        for meta_sel in ["meta[property='og:image']", "meta[name='twitter:image']"]:
            el = await page.query_selector(meta_sel)
            if el:
                content = await el.get_attribute("content")
                if content and content.startswith("http"):
                    featured_image = content
                    break

        return {
            "title": title,
            "body": body,
            "featured_image": featured_image,
            "inline_images": inline_images, # New field
            "source_url": page.url
        }
    except Exception as e:
        log.error(f"Extraction error: {e}")
        return None

async def fetch_yahoo_rss(url: str, state: State) -> List[Dict[str, str]]:
    log.info(f"Fetching Yahoo RSS: {url}")
    try:
        async with httpx.AsyncClient(timeout=15.0, follow_redirects=True) as client:
            response = await client.get(url, headers={"User-Agent": config.USER_AGENT})
            response.raise_for_status()
            
            soup = BeautifulSoup(response.content, "xml")
            items = soup.find_all("item")
            
            results = []
            for item in items:
                link = item.link.text if item.link else ""
                title = item.title.text if item.title else ""
                
                if link and not state.has_been_published(link):
                    results.append({"url": link, "title": title})
            
            log.info(f"Found {len(results)} new articles from Yahoo RSS.")
            return results
    except Exception as e:
        log.error(f"Error fetching Yahoo RSS: {e}")
    return []

async def get_yahoo_candidates_via_browser(url: str, state: State) -> List[Dict[str, str]]:
    """Scrape Yahoo News section page to find the latest article links."""
    context = await browser_manager.create_context(profile_type="scraper")
    try:
        page = await context.new_page()
        log.info(f"Scraping Yahoo News section: {url}")
        await page.goto(url, wait_until="domcontentloaded", timeout=30000)
        await asyncio.sleep(3)
        await handle_popups(page)
        
        # Yahoo News article links usually have a specific pattern
        # We look for <a> tags within the main content area
        links = await page.query_selector_all("a[href*='/news/'], a[href*='/politics/'], a[href*='/world/']")
        
        candidates = []
        for link in links:
            href = await link.get_attribute("href")
            if not href: continue
            
            # Make URL absolute
            if href.startswith("/"):
                href = f"https://news.yahoo.com{href}"
            
            if "yahoo.com" in href and "/news/" in href or "/politics/" in href or "/world/" in href:
                title = await link.inner_text()
                title = title.strip()
                
                if len(title) > 20 and not state.has_been_published(href):
                    if {"url": href, "title": title} not in candidates:
                        candidates.append({"url": href, "title": title})
            
            if len(candidates) >= 5: break # Only need a few candidates
            
        return candidates
    except Exception as e:
        log.error(f"Failed to scrape Yahoo candidates: {e}")
    finally:
        await context.close()
    return []

async def get_article_candidates(topic: Dict[str, Any], state: State) -> List[Dict[str, str]]:
    """
    Unified entry point to get candidates.
    'topic' now expects a dictionary with 'source', 'url', and 'google_topic'.
    """
    source = topic.get("source", "google").lower()
    
    if source == "yahoo":
        yahoo_url = topic.get("url") or "https://news.yahoo.com/politics/"
        if "rss" in yahoo_url.lower():
            return await fetch_yahoo_rss(yahoo_url, state)
        else:
            return await get_yahoo_candidates_via_browser(yahoo_url, state)
        
    # Default to Google News RSS
    google_topic = topic.get("google_topic", "WORLD")
    rss_url = topic.get("rss_url")
    
    if not rss_url:
        topic_id = GOOGLE_NEWS_TOPIC_IDS.get(google_topic.upper())
        if topic_id:
            rss_url = f"https://news.google.com/rss/topics/{topic_id}?hl={config.SCRAPER_LANG}&gl={config.SCRAPER_REGION}&ceid={config.SCRAPER_CEID}"
        else:
            rss_url = f"https://news.google.com/rss/search?q={google_topic}&hl={config.SCRAPER_LANG}&gl={config.SCRAPER_REGION}&ceid={config.SCRAPER_CEID}"
    
    log.info(f"Fetching Google News RSS: {rss_url}")
    try:
        async with httpx.AsyncClient(timeout=25.0, follow_redirects=True) as client:
            resp = await client.get(rss_url, headers={"User-Agent": config.USER_AGENT})
            soup = BeautifulSoup(resp.text, "xml")
            items = soup.find_all("item", limit=15)
            results = []
            for item in items:
                try:
                    decoded = new_decoderv1(item.link.text)
                    url = decoded['decoded_url'] if isinstance(decoded, dict) else decoded
                    if url and not state.has_been_published(url):
                        results.append({"url": url, "title": item.title.text})
                except: continue
            return results
    except Exception as e:
        log.error(f"Google RSS error: {e}")
    return []

@retry(attempts=3, delay=5.0)
async def scrape_specific_article(url: str, state: State) -> Optional[Dict[str, Any]]:
    context = await browser_manager.create_context(profile_type="scraper")
    try:
        page = await context.new_page()
        await page.goto(url, wait_until="domcontentloaded", timeout=45000)
        await asyncio.sleep(2)
        await handle_popups(page)
        await humanize_behavior(page)
        return await _extract_article(page)
    except Exception as e:
        log.error(f"Scraping failed for {url}: {e}")
        return None
    finally:
        await context.close()
