import asyncio
import os
import sys

# Ավելացնում ենք ընթացիկ թղթապանակը համակարգային ճանապարհին
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from scraper import get_article_candidates, scrape_specific_article
from state import State
from utils import log

async def test_scraper_flow():
    state = State()
    topic = "TECHNOLOGY"
    
    print(f"--- TESTING STEP 1.1 & 1.2: Fetching candidates for {topic} ---")
    candidates = await get_article_candidates(topic, state)
    
    if not candidates:
        print("❌ Error: No candidates found. Check internet connection or RSS URL.")
        return

    print(f"✅ Found {len(candidates)} candidates.")
    for i, c in enumerate(candidates[:3]):
        print(f"  {i+1}. {c['title']} -> {c['url'][:60]}...")

    # Փորձում ենք առաջին 3 թեկնածուներին
    for i in range(3):
        test_url = candidates[i]['url']
        print(f"\n--- TESTING STEP 1.3 - 1.6: Scraping article {i+1}: {test_url} ---")
        
        article = await scrape_specific_article(test_url, state)
        
        if article:
            print("\n✅ SCRAPE SUCCESSFUL!")
            print(f"📌 Title: {article['title']}")
            print(f"🖼️  Image: {article['featured_image']}")
            print(f"📝 Body Length: {len(article['body'])} characters")
            print("-" * 50)
            print(f"First 300 chars of body:\n{article['body'][:300]}...")
            print("-" * 50)
            return # Եթե մեկը ստացվեց, վերջացնում ենք թեստը
        else:
            print(f"❌ Scrape failed for article {i+1}. Trying next one...")
    
    print("\n❌ ALL TEST ARTICLES FAILED!")

if __name__ == "__main__":
    asyncio.run(test_scraper_flow())
