import asyncio
import os
import sys
import time
import schedule
import re
from datetime import datetime

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from config import config, refresh_config
from state import State
from scraper import get_article_candidates, scrape_specific_article
from ai_rewriter import rewrite_article, fact_check
from image_handler import get_image
from publisher import publish_article
from utils import log
from api_assistant import check_article_quality, generate_seo_metadata


async def publish_oldest_from_queue(state: State):
    """Finds the oldest pending article in the queue and publishes it."""
    queue = state.get_queue()
    pending = [a for a in queue if a.get("status") != "published"]

    if not pending:
        log.info("Queue is empty. No articles to drip-publish.")
        return False

    # Oldest is the first one in the list (added first)
    article = pending[0]
    log.info(f"Drip-Publishing oldest article from queue: {article['title']}")

    try:
        pub_url = await publish_article(
            title=article["title"],
            body=article["body"],
            category_id=article["category_id"],
            image_path=article["image_path"],
            source_url=article.get("source_url"),
            tags=article.get("tags", []),
            seo_desc=article.get("seo_desc", ""),
        )

        if pub_url:
            log.info(f"Successfully Drip-Published: {pub_url}")
            state.mark_as_published(article["id"], pub_url)
            return True
        else:
            log.error(f"Drip-Publish failed for: {article['title']}")
    except Exception as e:
        log.error(f"Error in drip-publish: {e}")

    return False


async def process_text_task(article, topic):
    """Handles AI rewriting, fact checking, and SEO generation."""
    log.info(f"Starting text processing for: {article['title']}")
    rew_result = await rewrite_article(
        article["title"], article["body"]
    )
    if (
        not rew_result
        or not rew_result.get("new_body")
        or len(rew_result.get("new_body", "")) < 400
    ):
        return None

    # Fact Check
    if config.PROMPT_FACT_CHECK:
        checked_body = await fact_check(
            article["body"], rew_result["new_body"]
        )
        if checked_body and len(checked_body) > 400:
            rew_result["new_body"] = checked_body

    # Restore Inline Images
    def restore_images(text):
        return re.sub(
            r"\[\[IMG_SRC:(http[^\]]+)\]\]",
            r'<img src="\1" style="max-width:100%; height:auto; border-radius:8px; margin: 15px 0;">',
            text,
        )

    rew_result["new_body"] = restore_images(rew_result["new_body"])

    # SEO Generation
    seo_data = generate_seo_metadata(
        rew_result["new_body"], rew_result["new_title"]
    )
    rew_result["seo_desc"] = seo_data.get(
        "seo_description", rew_result.get("seo_desc", "")
    )
    rew_result["tags"] = seo_data.get(
        "tags", rew_result.get("tags", [])
    )
    return rew_result


async def process_img_task(article):
    """Handles image downloading and FLUX AI cleaning."""
    log.info(f"Starting image processing for: {article['title']}")
    return await get_image(
        article.get("featured_image"), article["title"]
    )


async def run_cycle():
    # Force refresh config from DB
    refresh_config()
    state = State()
    
    # Record that the bot is active
    state.set_setting("bot_last_active", datetime.now().isoformat())

    # 1. SCRAPING PHASE
    selected_topics = state.get_next_topic_batch(batch_size=2)
    if selected_topics:
        log.info(f"SCRAPE PHASE - Processing {len(selected_topics)} topics.")
        for topic in selected_topics:
            try:
                log.info(
                    f"Processing Topic: {topic['name']} (ID: {topic['wp_category_id']})"
                )
                candidates = await get_article_candidates(
                    topic["google_topic"], state, rss_url=topic.get("rss_url")
                )

                if not candidates:
                    log.warning(f"No candidates found for topic: {topic['name']}")
                    continue

                success_in_topic = False
                for entry in candidates[:8]:
                    if success_in_topic:
                        break

                    log.info(f"Trying candidate: {entry['url']}")
                    article = await scrape_specific_article(entry["url"], state)

                    if not article:
                        log.warning(f"Could not scrape article from: {entry['url']}")
                        continue

                    if state.is_duplicate_topic(article["title"]):
                        log.info(f"Skipping duplicate title: {article['title']}")
                        continue

                    log.info(f"Checking article quality with API: {article['title']}")
                    if not check_article_quality(article["body"]):
                        log.info(f"Article rejected by API filter: {article['title']}")
                        continue

                    if "[[IMG_SRC:" in article["body"]:
                        article["body"] += (
                            "\n\n[CRITICAL INSTRUCTION FOR AI: The text above contains image placeholders like [[IMG_SRC:https://...]]. You MUST preserve these exact placeholders in your rewritten text exactly where they belong contextually.]"
                        )

                    # --- SEQUENTIAL PROCESSING ---
                    rewritten = await process_text_task(article, topic)
                    if not rewritten:
                        log.error(f"Text processing failed for: {article['title']}")
                        continue

                    image_path = await process_img_task(article)

                    article_data = {
                        "title": rewritten["new_title"],
                        "body": rewritten["new_body"],
                        "category_id": topic["wp_category_id"],
                        "topic_name": topic["name"],
                        "image_path": image_path,
                        "source_url": article["source_url"],
                        "tags": rewritten.get("tags", []),
                        "seo_desc": rewritten.get("seo_desc", ""),
                        "ai_tool": config.AI_TOOL,
                        "status": "pending",
                    }

                    state.add_to_queue(article_data)
                    state.record_published_url(
                        article["source_url"], rewritten["new_title"]
                    )
                    log.info(f"Successfully added to queue: {rewritten['new_title']}")
                    success_in_topic = True

            except Exception as e:
                log.error(
                    f"Critical error in scrape phase for {topic['name']}: {e}",
                    exc_info=True,
                )

    # 2. PUBLISH PHASE
    if config.AUTO_PUBLISH:
        log.info("PUBLISH PHASE - Checking queue for scheduled post.")
        published = await publish_oldest_from_queue(state)
        if published:
            log.info("Successfully published one article from queue.")
    
    state.record_last_run()
    log.info("CYCLE COMPLETE.")


def _run_cycle_sync():
    try:
        loop = asyncio.new_event_loop()
        asyncio.set_event_loop(loop)
        loop.run_until_complete(run_cycle())
        loop.close()
    except Exception as e:
        log.error(f"Sync error: {e}")


def main():
    log.info("ThepressBot Pro Operating...")
    _run_cycle_sync()
    
    interval_mins = (config.RUN_INTERVAL_HOURS * 60) + config.RUN_INTERVAL_MINUTES
    if interval_mins < 1:
        interval_mins = 10
        
    schedule.every(interval_mins).minutes.do(_run_cycle_sync)
    
    while True:
        schedule.run_pending()
        time.sleep(30)


if __name__ == "__main__":
    main()
