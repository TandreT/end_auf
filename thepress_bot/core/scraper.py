import asyncio
import random
import trafilatura
from typing import Dict, List, Optional, Any
from playwright.async_api import async_playwright, BrowserContext
from playwright_stealth import Stealth
from bs4 import BeautifulSoup
import httpx

from config import config
from db.manager import db
from utils import log

class StealthScraper:
    def __init__(self):
        self.browser = None
        self.context = None

    async def __aenter__(self):
        self.pw = await async_playwright().start()
        self.browser = await self.pw.chromium.launch(headless=config.HEADLESS_MODE)
        self.context = await self.browser.new_context(
            user_agent="Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/122.0.0.0 Safari/537.36",
            viewport={"width": 1280, "height": 720}
        )
        return self

    async def __aexit__(self, exc_type, exc, tb):
        if self.context: await self.context.close()
        if self.browser: await self.browser.close()
        if hasattr(self, 'pw'): await self.pw.stop()

    async def scrape_article(self, url: str) -> Optional[Dict[str, Any]]:
        page = await self.context.new_page()
        await Stealth().apply_stealth_async(page)
        
        try:
            log.info(f"Navigating to: {url}")
            # Use networkidle to ensure redirects are finished
            await page.goto(url, wait_until="networkidle", timeout=60000)
            await asyncio.sleep(3) # Extra stability
            
            # Safe evaluation
            try:
                await page.evaluate("() => { document.querySelectorAll('[class*=\"modal\"],[class*=\"popup\"],#onetrust-consent-sdk').forEach(el => el.remove()); }")
            except: pass
            
            html = await page.content()
            title = await page.title()
            
            # Trafilatura for high-quality extraction
            content = trafilatura.extract(html, include_comments=False, include_tables=True)
            
            if not content or len(content) < config.MIN_ARTICLE_LEN:
                log.warning(f"Content too short or empty for: {url}")
                return None
                
            featured_image = None
            try:
                featured_image = await self._get_featured_image(page)
            except: pass

            return {
                "title": title.strip(),
                "body": content,
                "source_url": page.url,
                "featured_image": featured_image
            }
        except Exception as e:
            log.error(f"Scrape error for {url}: {e}")
            return None
        finally:
            await page.close()

    async def _get_featured_image(self, page) -> Optional[str]:
        return await page.evaluate("""() => {
            const og = document.querySelector('meta[property="og:image"]');
            if (og && og.content) return og.content;
            const twitter = document.querySelector('meta[name="twitter:image"]');
            if (twitter && twitter.content) return twitter.content;
            const firstImg = document.querySelector('article img, main img, img[width="1200"]');
            return firstImg ? firstImg.src : null;
        }""")

async def get_news_links(topic_query: str) -> List[str]:
    """Fetches direct article links from Google News RSS."""
    from googlenewsdecoder import new_decoderv1
    rss_url = f"https://news.google.com/rss/search?q={topic_query}&hl=en-US&gl=US&ceid=US:en"
    log.info(f"Fetching RSS: {rss_url}")
    
    headers = {"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/122.0.0.0 Safari/537.36"}
    
    async with httpx.AsyncClient(timeout=30.0, follow_redirects=True) as client:
        try:
            resp = await client.get(rss_url, headers=headers)
            if resp.status_code != 200:
                log.error(f"RSS Error: {resp.status_code}")
                return []
            
            soup = BeautifulSoup(resp.text, "xml")
            links = []
            for item in soup.find_all("item")[:10]:
                raw_link = item.link.text
                try:
                    # Decoding Google News links is crucial for direct access
                    decoded = new_decoderv1(raw_link)
                    url = decoded["decoded_url"] if isinstance(decoded, dict) else decoded
                    links.append(url)
                except Exception as e:
                    log.debug(f"Decoding failed for {raw_link}: {e}")
                    links.append(raw_link)
            return list(set(links)) # Unique links only
        except Exception as e:
            log.error(f"Failed to fetch news links: {e}")
            return []
