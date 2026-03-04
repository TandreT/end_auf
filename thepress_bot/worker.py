import asyncio
import time
from datetime import datetime
from db.manager import db
from core.scraper import StealthScraper, get_news_links
from core.ai_engine import AIEngine
from config import config
from utils import log

class BotWorker:
    def __init__(self):
        self.running = False
        self.ai = AIEngine(config.GEMINI_API_KEY)

    async def start(self):
        self.running = True
        log.info("Bot Worker Started.")
        while self.running:
            try:
                await self.run_cycle()
            except Exception as e:
                log.error(f"Worker cycle error: {e}")
            
            # Sleep based on config
            interval = (config.RUN_INTERVAL_HOURS * 3600) + (config.RUN_INTERVAL_MINUTES * 60)
            await asyncio.sleep(max(interval, 60))

    async def stop(self):
        self.running = False
        log.info("Bot Worker Stopped.")

    async def run_cycle(self):
        log.info("Starting new bot cycle...")
        db.set_setting("bot_last_active", datetime.now().isoformat())
        
        topics = db.get_all_topics()
        async with StealthScraper() as scraper:
            for topic in topics:
                links = await get_news_links(topic['google_topic'])
                for link in links[:5]:
                    # Check if already processed
                    if db.get_setting(f"processed_{link}"): continue
                    
                    # 1. Scrape
                    article = await scraper.scrape_article(link)
                    if not article: continue
                    
                    # 2. Parallel Processing (AI + SEO/Image)
                    # We can use asyncio.gather here for true parallelism
                    ai_task = self.ai.rewrite_article(article['title'], article['body'])
                    seo_task = self.ai.generate_seo(article['body'])
                    
                    rewritten, seo = await asyncio.gather(ai_task, seo_task)
                    
                    if rewritten:
                        # 3. Add to Queue
                        db.add_to_queue({
                            "title": rewritten['new_title'],
                            "body": rewritten['new_body'],
                            "category_id": topic['wp_category_id'],
                            "topic_name": topic['name'],
                            "source_url": link,
                            "tags": seo['tags'],
                            "seo_desc": seo['seo_desc'],
                            "status": "pending"
                        })
                        db.set_setting(f"processed_{link}", True)
                        log.info(f"Article added to queue: {rewritten['new_title']}")

if __name__ == "__main__":
    worker = BotWorker()
    asyncio.run(worker.start())
