import asyncio
import os
import sys
import time
from datetime import datetime

# Add project root to path for imports
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from config import config, refresh_config
from state import State
from scraper import get_article_candidates, scrape_specific_article
from ai_rewriter import rewrite_article, fact_check
from image_handler import get_image, process_image_with_flux
from publisher import publish_article
from utils import log
from database import save_setting

async def prepare_next_article(state: State):
    """
    Finds the next category in order and prepares one article for the queue.
    """
    selected_topics = state.get_next_topic_batch(batch_size=1)
    if not selected_topics:
        log.warning("No active categories found to process.")
        return False

    topic = selected_topics[0]
    log.info(f"--- PREPARING NEXT ARTICLE for category: {topic['name']} ---")
    
    try:
        candidates = await get_article_candidates(topic, state)
        if not candidates:
            log.warning(f"No new candidates for {topic['name']}.")
            return False

        for entry in candidates[:10]:
            source_url = entry["url"]
            if state.has_been_published(source_url):
                continue

            article = await scrape_specific_article(source_url, state)
            if not article or state.is_duplicate_topic(article["title"]):
                continue

            # AI Process
            rewritten = await rewrite_article(article["title"], article["body"])
            if not rewritten or len(rewritten.get("new_body", "")) < config.MIN_ARTICLE_LEN:
                continue

            checked_body = await fact_check(article["body"], rewritten["new_body"])
            rewritten["new_body"] = checked_body

            # Image Process
            image_path = await get_image(article.get("featured_image"), rewritten["new_title"])
            if image_path:
                log.info(f"Applying FLUX processing...")
                flux_path = await process_image_with_flux(image_path)
                if flux_path:
                    if os.path.exists(image_path): os.remove(image_path)
                    image_path = flux_path

            # SAVE TO QUEUE (Status: pending)
            article_data = {
                "title": rewritten["new_title"],
                "body": rewritten["new_body"],
                "category_id": topic["wp_category_id"],
                "topic_name": topic["name"],
                "image_path": image_path,
                "source_url": source_url,
                "tags": rewritten.get("tags", []),
                "seo_desc": rewritten.get("seo_desc", ""),
                "ai_tool": config.AI_TOOL,
                "status": "pending"
            }
            state.add_to_queue(article_data)
            # Mark URL as seen to avoid duplicate preparation
            state.record_published_url(source_url, rewritten["new_title"])
            log.info(f"Article prepared and added to PENDING queue: {rewritten['new_title']}")
            return True

    except Exception as e:
        log.error(f"Error preparing article: {e}")
    return False

async def publish_oldest_pending(state: State):
    """
    Publishes the oldest article currently in the pending queue.
    """
    queue = state.get_queue()
    if not queue:
        log.info("Queue is empty. Nothing to publish yet.")
        return False

    article = queue[0] # Oldest is first
    log.info(f"--- AUTO-PUBLISHING FROM QUEUE: {article['title']} ---")
    
    try:
        pub_url = await publish_article(
            title=article["title"],
            body=article["body"],
            category_id=article["category_id"],
            image_path=article["image_path"],
            source_url=article.get("source_url"),
            tags=article.get("tags", []),
            seo_desc=article.get("seo_desc", ""),
            inline_images=article.get("inline_images", [])
        )
        
        if pub_url:
            log.info(f"SUCCESSFULLY PUBLISHED: {pub_url}")
            state.mark_as_published(article["id"], pub_url)
            return True
        else:
            log.error(f"Failed to publish article from queue: {article['title']}")
    except Exception as e:
        log.error(f"Publishing error: {e}")
    
    return False

async def run_cycle():
    """
    Main Cycle Logic:
    1. Publish what's already in the queue.
    2. Immediately prepare the next one so the user has time to edit it.
    """
    refresh_config()
    state = State()
    
    # Step 1: Publish the oldest article if any
    if config.AUTO_PUBLISH:
        await publish_oldest_pending(state)
    
    # Step 2: Ensure we always have at least one article pending for the NEXT run
    queue = state.get_queue()
    if len(queue) < 1:
        log.info("Queue is empty or low. Preparing the next post in advance...")
        await prepare_next_article(state)

    save_setting("last_run", datetime.now().isoformat())

def _run_cycle_sync():
    try:
        loop = asyncio.new_event_loop()
        asyncio.set_event_loop(loop)
        loop.run_until_complete(run_cycle())
        loop.close()
    except Exception as e: 
        log.error(f"Sync error: {e}")

def main():
    log.info("ThepressBot Pro - Starting 24/7 Buffer Mode")
    
    # Run first cycle
    _run_cycle_sync()
    
    while True:
        refresh_config()
        interval = max(1, config.RUN_INTERVAL_MINUTES)
        log.info(f"Next post in {interval} minutes. You can edit the 'Pending' article in the UI now.")
        
        time.sleep(interval * 60)
        _run_cycle_sync()

if __name__ == "__main__":
    main()
