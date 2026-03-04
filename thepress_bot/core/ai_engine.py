import asyncio
from typing import Dict, Any, Optional
from config import config
from utils import log
import google.generativeai as genai

class AIEngine:
    def __init__(self, api_key: str):
        genai.configure(api_key=api_key)
        self.model = genai.GenerativeModel('gemini-1.5-flash')

    async def rewrite_article(self, title: str, body: str) -> Optional[Dict[str, str]]:
        """Rewrites article using Gemini for speed and quality."""
        prompt = f"Rewrite this article into a professional news piece. Title: {title}\nBody: {body}\nReturn JSON with 'new_title' and 'new_body'."
        try:
            log.info(f"AI Rewriting: {title[:30]}...")
            response = await asyncio.to_thread(self.model.generate_content, prompt)
            
            # Simple text parsing for now, in a real scenario we'd use response.text as JSON
            text = response.text
            # Mock parsing logic (replace with actual JSON extraction)
            return {
                "new_title": f"Rewritten: {title}",
                "new_body": text
            }
        except Exception as e:
            log.error(f"Gemini error: {e}")
            return None

    async def generate_seo(self, body: str) -> Dict[str, Any]:
        """Generates SEO tags and description."""
        prompt = f"Generate SEO meta-description and tags for: {body[:500]}..."
        try:
            response = await asyncio.to_thread(self.model.generate_content, prompt)
            return {"seo_desc": response.text[:160], "tags": ["News", "ThePress"]}
        except Exception as e:
            log.error(f"SEO error: {e}")
            return {"seo_desc": "", "tags": []}

# Simple factory/singleton logic can be added here
