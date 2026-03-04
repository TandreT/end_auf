import asyncio
import os
import sys

# Add project root to path
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from state import State
from scraper import get_article_candidates, scrape_specific_article
from ai_rewriter import rewrite_article
from image_handler import get_image
from config import config
from utils import log

async def test_full_cycle():
    state = State()
    print("\n" + "="*60)
    print("🚀 STARTING FULL BOT CYCLE TEST")
    print("="*60)

    # STEP 1: Find an article
    print("\n[PHASE 1] Scraping for candidates (Topic: TECHNOLOGY)...")
    candidates = await get_article_candidates("TECHNOLOGY", state)
    
    if not candidates:
        print("❌ FAILED: No candidates found.")
        return

    target = candidates[0]
    print(f"✅ Found candidate: {target['title']}")
    print(f"🔗 URL: {target['url']}")

    # STEP 2: Scrape content and image URL
    print("\n[PHASE 2] Extracting full content and featured image...")
    article = await scrape_specific_article(target['url'], state)
    
    if not article or not article.get('body'):
        print("❌ FAILED: Could not extract article content.")
        return

    print(f"✅ Content extracted ({len(article['body'])} chars)")
    print(f"🖼️ Featured Image URL: {article.get('featured_image', 'None')}")

    # STEP 3: Download and process image
    print("\n[PHASE 3] Downloading and optimizing image...")
    image_path = await get_image(article.get('featured_image'), article['title'])
    
    if image_path and os.path.exists(image_path):
        print(f"✅ Image processed and saved: {image_path}")
    else:
        print("⚠️ WARNING: Image download/processing failed.")

    # STEP 4: AI Rewrite
    print("\n[PHASE 4] Sending to AI for professional rewrite...")
    # Temporarily set headless to True for clean logs, but AI uses browser
    config.HEADLESS_MODE = True 
    
    rewrite_result = await rewrite_article(article['title'], article['body'])
    
    if rewrite_result and rewrite_result.get('new_body'):
        print("\n" + "="*60)
        print("🎉 FULL CYCLE SUCCESSFUL!")
        print("="*60)
        print(f"ORIGINAL TITLE: {article['title']}")
        print(f"NEW TITLE:      {rewrite_result['new_title']}")
        print(f"SEO DESC:       {rewrite_result['seo_desc']}")
        print(f"IMAGE PATH:     {image_path}")
        print("-" * 60)
        print(f"CONTENT PREVIEW:\n{rewrite_result['new_body'][:500]}...")
    else:
        print("❌ FAILED: AI rewriting stage failed.")

if __name__ == "__main__":
    asyncio.run(test_full_cycle())
