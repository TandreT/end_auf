import asyncio
import json
from playwright.async_api import async_playwright
from core_engine.db_manager import WorkspaceDB
from core_engine.browser_factory import BrowserFactory

class PipelineManager:
    """
    Orchestrates the full automation cycle for a specific workspace.
    Կառավարում է տվյալ Workspace-ի ավտոմատացման ողջ շղթան:
    """
    
    def __init__(self, workspace_name: str, root_dir: str = "."):
        self.workspace_name = workspace_name
        self.db = WorkspaceDB(workspace_name, root_dir)
        self.browser_factory = BrowserFactory(workspace_name, root_dir)
        self.settings = self._load_settings()

    def _load_settings(self) -> dict:
        """Կարդում է բոլոր կարգավորումները SQLite-ի settings աղյուսակից:"""
        settings = {}
        with self.db._get_connection() as conn:
            rows = conn.execute("SELECT key, value FROM settings").fetchall()
            for row in rows:
                settings[row['key']] = row['value']
        return settings

    async def run_cycle(self):
        """Գործարկում է մեկ ամբողջական աշխատանքային ցիկլ:"""
        self.db.add_log("INFO", "PIPELINE", f"Starting automation cycle for {self.workspace_name}")
        
        async with async_playwright() as p:
            try:
                # 1. Initialize Stealth Browser
                headless = self.settings.get("headless_mode", "True") == "True"
                context = await self.browser_factory.create_stealth_context(p, headless=headless)
                page = await context.new_page()
                
                # 2. STEP: SCRAPING
                await self._step_scrape(page)
                
                # 3. STEP: REWRITING (AI Processing)
                await self._step_rewrite()
                
                # 4. STEP: PUBLISHING
                await self._step_publish(page)
                
                await context.close()
                self.db.add_log("INFO", "PIPELINE", "Automation cycle completed successfully.")
                
            except Exception as e:
                self.db.add_log("ERROR", "PIPELINE", f"Critical failure in pipeline: {str(e)}")
                print(f"[!] Pipeline Error in {self.workspace_name}: {e}")

    async def _step_scrape(self, page):
        """Նորությունների որոնման և հավաքագրման քայլ:"""
        self.db.add_log("INFO", "SCRAPER", "Searching for new articles...")
        # Այստեղ կլինի ձեր սքրեյփերի տրամաբանությունը
        # Օրինակ՝ գնալ RSS հղումով կամ Google News-ով
        pass

    async def _step_rewrite(self):
        """AI-ով վերաշարադրման քայլ:"""
        pending = self.db.get_pending_tasks(status="scraped")
        if not pending:
            return

        self.db.add_log("INFO", "AI_REWRITER", f"Found {len(pending)} articles to rewrite.")
        
        # Վերցնում ենք Workspace-ի հատուկ պրոմպտը
        instruction = self.db.get_prompt("rewrite_instruction")
        
        for article in pending:
            try:
                self.db.add_log("DEBUG", "AI_REWRITER", f"Processing: {article['title']}")
                # Այստեղ կլինի AI կանչը (Gemini/ChatGPT)
                # rewritten_body = await ai_call(article['body'], instruction)
                
                # Թարմացնում ենք կարգավիճակը բազայում
                self.db.update_article(article['id'], {"status": "rewritten"})
            except Exception as e:
                self.db.add_log("WARNING", "AI_REWRITER", f"Failed to rewrite {article['id']}: {e}")

    async def _step_publish(self, page):
        """WordPress-ում հրապարակման քայլ:"""
        ready = self.db.get_pending_tasks(status="rewritten")
        if not ready:
            return

        self.db.add_log("INFO", "PUBLISHER", f"Found {len(ready)} articles ready to publish.")
        
        # Վերցնում ենք WordPress-ի տվյալները հենց բազայից
        wp_user = self.settings.get("wp_username")
        wp_pass = self.settings.get("wp_password")
        
        for article in ready:
            try:
                # Հրապարակման լոգիկա (Playwright-ով կամ API-ով)
                # pub_url = await wp_publish(page, article, wp_user, wp_pass)
                
                self.db.update_article(article['id'], {"status": "published", "published_url": "https://site.com/p1"})
                self.db.add_log("INFO", "PUBLISHER", f"Published: {article['title']}")
            except Exception as e:
                self.db.add_log("ERROR", "PUBLISHER", f"Failed to publish {article['id']}: {e}")

if __name__ == "__main__":
    import sys
    if len(sys.argv) < 2:
        print("Usage: python pipeline_manager.py <workspace_name>")
        sys.exit(1)
        
    name = sys.argv[1]
    manager = PipelineManager(name)
    asyncio.run(manager.run_cycle())
