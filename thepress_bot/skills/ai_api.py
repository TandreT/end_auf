"""
AI Rewrite Engine using g4f (GPT4Free) for fast, headless, API-driven generation.
"""
from typing import Optional, Dict, Any
import asyncio
import re
from g4f.client import Client # type: ignore
from schema import FormattedArticle # type: ignore
from config import config # type: ignore
from utils import log # type: ignore

def _parse_ai_output(output: str, original_title: str) -> FormattedArticle:
    """Parses strictly formatted XML tags from AI response with fallback."""
    if not output:
        return FormattedArticle(new_title=original_title, new_body="", seo_desc="")

    # Clean up standard AI conversational filler
    clean_output = re.sub(r'^(Sure|Certainly|Okay|Here is).*?:\s*', '', output, flags=re.IGNORECASE | re.DOTALL)
    
    title_match = re.search(r'<title>(.*?)</title>', clean_output, re.S | re.I)
    body_match = re.search(r'<body>(.*?)</body>', clean_output, re.S | re.I)
    seo_match = re.search(r'<seo>(.*?)</seo>', clean_output, re.S | re.I)
    
    new_title = title_match.group(1).strip() if title_match else original_title
    new_body = body_match.group(1).strip() if body_match else ""
    seo_desc = seo_match.group(1).strip() if seo_match else ""

    # Fallback: if no body tag but significant output, use the whole output
    if not new_body or len(new_body) < 200:
        if len(clean_output) > 200:
            log.info("Headless AI: BODY tag missing or short, using full output.")
            new_body = clean_output
            
    return FormattedArticle(
        new_title=new_title,
        new_body=new_body,
        seo_desc=seo_desc
    )

async def rewrite_article_headless(original_title: str, original_body: str) -> Optional[FormattedArticle]:
    """Headless API call to Free GPT/Gemini models via g4f."""
    if not config.PROMPT_ARTICLE: return None
    
    strict_formatting_rules = "\n\nCRITICAL RULE: You MUST return your answer wrapped exactly in these XML tags, with no markdown code blocks:\n<title>Your generated headline here</title>\n<body>Your full rewritten article here</body>\n<seo>Your SEO meta description here</seo>"
    
    final_prompt = config.PROMPT_ARTICLE.replace("{original_title}", original_title).replace("{original_body}", original_body[:8000])
    final_prompt += strict_formatting_rules

    try:
        log.info("Sending prompt via headless g4f API...")
        client = Client()
        # Ensure we don't block the async loop
        model_name = "gpt-4" if config.AI_TOOL.lower() == "chatgpt" else "gemini"
        
        response = await asyncio.to_thread(
            client.chat.completions.create,
            model=model_name,
            messages=[{"role": "user", "content": final_prompt}]
        )
        
        output = response.choices[0].message.content
        if not output: return None
        
        log.info(f"Received API response (length: {len(output)})")
        return _parse_ai_output(output, original_title)
        
    except Exception as e:
        log.error(f"Headless AI API Error: {e}")
        return None
