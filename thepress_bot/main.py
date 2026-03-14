import asyncio
import os
import sys
import json

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from config import config, refresh_config  # type: ignore
from state import State  # type: ignore
from scraper import get_article_candidates, scrape_specific_article  # type: ignore
from ai_rewriter import rewrite_article, fact_check  # type: ignore
from image_handler import get_image  # type: ignore
from publisher import publish_article  # type: ignore
from utils import log  # type: ignore

async def publish_oldest_from_queue(state: State):
    """Finds the oldest ready article in the queue and publishes it."""
    queue = state.get_queue()
    ready = [a for a in queue if a.get("status") == "ready"]
    
    if not ready:
        log.info("Queue has no 'ready' articles to drip-publish.")
        return False
    
    article = ready[0]
    log.info(f"Drip-Publishing oldest ready article from queue: {article['title']}")
    
    try:
        pub_url = await publish_article(
            title=article["title"],
            body=article["body"],
            category_id=article["category_id"],
            image_path=article.get("image_path", ""),
            source_url=article.get("source_url"),
            tags=article.get("tags", []),
            seo_desc=article.get("seo_desc", "")
        )
        
        if pub_url:
            log.info(f"Successfully Drip-Published: {pub_url}")
            state.record_publish(topic_name=article["topic_name"], ai_tool=article.get("ai_tool", "unknown"))
            state.mark_as_published(article["id"], pub_url)
            return True
        else:
            log.error(f"Drip-Publish failed for: {article['title']}")
    except Exception as e:
        log.error(f"Error in drip-publish: {e}")
    
    return False

async def process_pipeline_steps(state: State):
    """State Machine Pipeline: Process existing items before scraping new ones."""
    queue = state.get_queue()
    
    # 1. PROCESS 'scraped' -> 'rewritten'
    scraped_items = [a for a in queue if a.get("status") in ("scraped", "failed_rewrite")]
    for item in scraped_items:
        log.info(f"Pipeline: AI Rewriting -> {item['title']}")
        try:
            rewritten = await rewrite_article(item["title"], item["body"])

            if not rewritten or len(rewritten.get("new_body", "")) < 400:
                log.warning(f"UI Rewrite failed/too short for {item['title']}, falling back to Headless API (g4f)...")
                from skills.ai_api import rewrite_article_headless
                api_res = await rewrite_article_headless(item["title"], item["body"])

                if api_res and len(api_res.new_body) > 400 and "requires 2 requests per use" not in api_res.new_body:
                    rewritten = {
                        "new_title": api_res.new_title,
                        "new_body": api_res.new_body,
                        "seo_desc": api_res.seo_desc,
                        "tags": api_res.tags
                    }
                else:
                    log.warning("Headless API also failed.")
                    state.update_queue_status(item["id"], "failed_rewrite")
                    continue
            checked_body = await fact_check(item["body"], rewritten["new_body"])
            
            updates = {
                "title": rewritten["new_title"],
                "body": checked_body,
                "seo_desc": rewritten.get("seo_desc", ""),
                "tags": json.dumps(rewritten.get("tags", [])),
                "status": "rewritten"
            }
            state.update_queue_fields(item["id"], updates)
            log.info(f"Pipeline: Rewrite success -> {rewritten['new_title']}")
        except Exception as e:
            log.error(f"Rewrite error: {e}")
            state.update_queue_status(item["id"], "failed_rewrite")

    queue = state.get_queue() # Refresh queue state

    # 2. PROCESS 'rewritten' -> 'ready'
    rewritten_items = [a for a in queue if a.get("status") in ("rewritten", "failed_image")]
    for item in rewritten_items:
        log.info(f"Pipeline: Generating Image -> {item['title']}")
        try:
            image_path = await get_image(item.get("image_path"), item["title"]) # Original image URL was stored in image_path during scrape
            
            if not image_path:
                log.warning(f"Could not get image for: {item['title']}. Proceeding without featured image.")
                
            updates = {
                "image_path": image_path if image_path else "",
                "status": "ready"
            }
            state.update_queue_fields(item["id"], updates)
            log.info(f"Pipeline: Image success -> {item['title']}")
        except Exception as e:
            log.error(f"Image gen error: {e}")
            state.update_queue_status(item["id"], "failed_image")

    queue = state.get_queue() # Refresh queue state

    # Note: Auto-publish is handled in run_cycle() -> publish_oldest_from_queue()
    # to avoid double-publishing.


async def run_cycle():
    refresh_config()
    state = State()

    # 0. UPDATE RUN STATE IMMEDIATELY (To sync timer)
    state.update_last_run()

    # 1. Pipeline Processing (Advance existing items in DB)
    await process_pipeline_steps(state)

    # 2. SCRAPE PHASE (If we don't have enough ready/scraped items)
    queue = state.get_queue()
    active_items = [a for a in queue if a.get("status") not in ("published", "failed_rewrite", "failed_image")]
    
    if len(active_items) < 3:
        selected_topics = state.get_next_topic_batch(batch_size=2)
        if selected_topics:
            log.info(f"SCRAPE PHASE - Processing {len(selected_topics)} categories.")
            for topic in selected_topics:
                try:
                    candidates = await get_article_candidates(topic["google_topic"], state, rss_url=topic.get("rss_url"))
                    success_in_topic = False
                    for entry in candidates[:5]:  # Try up to 5 candidates
                        if success_in_topic: break
                        
                        article = await scrape_specific_article(entry["url"], state)
                        if not article or state.is_duplicate_topic(article["title"]): continue

                        article_data = {
                            "title": article["title"],
                            "body": article["body"],
                            "category_id": topic["wp_category_id"],
                            "topic_name": topic["name"],
                            "image_path": article.get("featured_image", ""), # Store original URL temporarily
                            "source_url": article["source_url"],
                            "tags": [],
                            "seo_desc": "",
                            "ai_tool": config.AI_TOOL,
                            "status": "scraped" # Enter pipeline at step 1
                        }
                        state.add_to_queue(article_data)
                        state.record_published_url(article["source_url"], article["title"])
                        log.info(f"Scraped and queued: {article['title']}")
                        success_in_topic = True
                except Exception as e:
                    log.error(f"Error in scrape phase for {topic['name']}: {e}")

    # 3. PUBLISH PHASE (Drip Content)
    if config.AUTO_PUBLISH:
        log.info("PUBLISH PHASE - Checking queue for scheduled post.")
        await publish_oldest_from_queue(state)
    else:
        log.info("Auto-Publish is OFF. Articles will remain in queue for manual review.")

    log.info("CYCLE COMPLETE.")

async def main_loop():
    log.info("ThepressBot Pro Operating...")
    
    run_once = os.environ.get("RUN_ONCE") == "1"
    
    while True:
        try:
            refresh_config()
            await run_cycle()
        except Exception as e:
            log.error(f"Critical error in main loop: {e}")
            
        if run_once:
            log.info("RUN_ONCE is set. Exiting cycle to free RAM for next instance.")
            break
        
        interval = config.RUN_INTERVAL_MINUTES if config.RUN_INTERVAL_MINUTES > 0 else config.RUN_INTERVAL_HOURS * 60
        if interval < 1: interval = 10
        log.info(f"Cycle complete. Waiting {interval} minutes for next run...")
        await asyncio.sleep(interval * 60)

if __name__ == "__main__":
    try:
        asyncio.run(main_loop())
    except KeyboardInterrupt:
        log.info("Bot stopped by user.")
    except Exception as e:
        log.critical(f"Bot crashed: {e}")
