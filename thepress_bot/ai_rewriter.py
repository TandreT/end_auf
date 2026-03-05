import os
import json
import re
import asyncio
from typing import Dict, Any, Optional
import google.generativeai as genai
from config import config
from utils import log

# --- CONFIG GEMINI ---
def _get_gemini_model():
    if not config.GEMINI_API_KEY:
        raise ValueError("Gemini API Key is missing in settings.json")
    genai.configure(api_key=config.GEMINI_API_KEY)
    return genai.GenerativeModel('gemini-1.5-flash') # Flash is fast and free

async def rewrite_article(original_title: str, original_body: str) -> Optional[Dict[str, Any]]:
    """
    Rewrites an article using Google Gemini API.
    Professional, fast, and API-based.
    """
    try:
        model = _get_gemini_model()
        
        # We request a structured response to make parsing bulletproof
        prompt = f"""
        {config.PROMPT_ARTICLE}

        Respond ONLY in the following JSON format:
        {{
            "new_title": "Rewritten catchy headline",
            "new_body": "Full rewritten article content with subheadings",
            "seo_desc": "Meta description 150-158 chars",
            "tags": ["tag1", "tag2", "tag3"]
        }}

        Original Title: {original_title}
        Original Content: {original_body[:8000]}
        """

        log.info("Sending request to Gemini API...")
        # Gemini Free has rate limits, we add a small safety delay
        await asyncio.sleep(1) 
        
        response = model.generate_content(prompt)
        
        if not response.text:
            log.error("Gemini API returned an empty response.")
            return None

        # Clean JSON from potential markdown markers (```json ... ```)
        clean_json = re.sub(r'```json|```', '', response.text).strip()
        data = json.loads(clean_json)
        
        log.info(f"Successfully rewritten: {data.get('new_title')}")
        return data

    except Exception as e:
        log.error(f"Gemini Rewrite failed: {e}")
        return None

async def fact_check(orig: str, rew: str) -> str:
    """
    Checks the rewritten article for factual accuracy using Gemini.
    """
    try:
        model = _get_gemini_model()
        prompt = f"""
        {config.PROMPT_FACT_CHECK}
        
        Original: {orig[:5000]}
        Rewritten: {rew[:5000]}
        
        Return ONLY the corrected article body.
        """
        
        response = model.generate_content(prompt)
        return response.text.strip() if response.text else rew
        
    except Exception as e:
        log.error(f"Fact check failed: {e}")
        return rew
