import asyncio
import os
import random
from typing import Dict, List, Optional, Any
from bs4 import BeautifulSoup
from newspaper import Article
from googlenewsdecoder import new_decoderv1
from curl_cffi import requests as cffi_requests
from config import config
from utils import log, retry, clean_text
from state import State

# --- ՔԱՅԼ 1.1: ԱՂԲՅՈՒՐՆԵՐԻ ՀԱՅՏՆԱԲԵՐՈՒՄ ---
async def get_article_candidates(google_topic: str, state: State, rss_url: Optional[str] = None) -> List[Dict[str, str]]:
    if not rss_url:
        rss_url = f"https://news.google.com/rss/search?q={google_topic}&hl={config.SCRAPER_LANG}&gl={config.SCRAPER_REGION}&ceid={config.SCRAPER_CEID}"
    
    log.debug(f"Fetching RSS: {rss_url}")
    try:
        response = cffi_requests.get(rss_url, impersonate="chrome120", timeout=20)
        if response.status_code != 200:
            return []
            
        soup = BeautifulSoup(response.text, "xml")
        items = soup.find_all("item", limit=20)
        results = []
        for item in items:
            try:
                decoded = new_decoderv1(item.link.text)
                url = decoded['decoded_url'] if isinstance(decoded, dict) and decoded.get('status') else decoded
                if url and not state.has_been_published(url):
                    results.append({"url": url, "title": item.title.text})
            except: continue
        return results
    except Exception as e:
        log.error(f"RSS error: {e}")
        return []

# --- ՔԱՅԼ 1.2: ՀՈԴՎԱԾԻ ՔԱՇՈՒՄ ---
@retry(attempts=2, delay=3.0)
async def scrape_specific_article(url: str, state: State) -> Optional[Dict[str, Any]]:
    log.info(f"Scraping: {url}")
    
    try:
        # 1. Stealth HTTP Fetch
        response = cffi_requests.get(url, impersonate="chrome120", timeout=20)
        
        # 2. Parsing using Newspaper
        # Note: Newspaper4k doesn't need set_html, it has a built-in download/parse flow
        article = Article(url)
        if response.status_code == 200:
            article.download(input_html=response.text)
        else:
            # If curl_cffi failed, newspaper might still work with its own downloader
            article.download()
            
        article.parse()
        
        # 3. Validation
        if not article.text or len(article.text) < 400:
            log.debug("Newspaper extraction failed or content too short.")
            return None

        # 4. Result
        return {
            "title": article.title.strip(),
            "body": clean_text(article.text),
            "featured_image": article.top_image,
            "source_url": url
        }

    except Exception as e:
        log.error(f"Scrape failed: {e}")
        return None
