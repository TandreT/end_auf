import google.generativeai as genai
from config import config
from utils import log

# Configure Gemini API
# Assuming we will add GEMINI_API_KEY to config and settings.json
try:
    if config.GEMINI_API_KEY:
        genai.configure(api_key=config.GEMINI_API_KEY)
except AttributeError:
    log.warning("GEMINI_API_KEY not found in config. API filtering will be disabled.")


def check_article_quality(text: str) -> bool:
    """
    Phase 3: Smart Filtering.
    Uses Gemini API to determine if the scraped text is a full article or just junk/clickbait.
    Returns True if it's a good article, False otherwise.
    """
    try:
        if not hasattr(config, "GEMINI_API_KEY") or not config.GEMINI_API_KEY:
            # If no API key, default to True so we don't break the flow
            return True

        model = genai.GenerativeModel("gemini-2.5-flash")
        prompt = f"""
        Read the following text scraped from a news website. 
        Determine if this contains a real news article or story. 
        News articles usually have a few paragraphs of text, quotes, or story details.
        IGNORE cookie warnings, navigation menus, or subscribe popups at the top/bottom.
        
        If it contains a real news story (even if it has some junk mixed in), answer ONLY 'YES'.
        If it is purely an error page, a login wall, or completely empty, answer ONLY 'NO'.
        
        TEXT:
        {text[:2500]}
        """

        response = model.generate_content(prompt)
        answer = response.text.strip().upper()

        if "YES" in answer or "TRUE" in answer:
            return True
        elif len(text) > 1000:
            # Fallback: if the text is decently long, assume it's an article despite Gemini's doubts
            log.warning(
                f"API filter said NO, but text is {len(text)} chars long. Letting it pass."
            )
            return True
        else:
            log.info(f"Article rejected by Gemini API. Response was: {answer}")
            return False

    except Exception as e:
        log.error(f"Gemini API Filtering Error: {e}")
        import time
        if "429" in str(e):
            log.warning("Rate limit reached. Sleeping for 15 seconds before continuing.")
            time.sleep(15)
        return True  # Default to True on error to not lose data


def generate_seo_metadata(text: str, title: str) -> dict:
    """
    Phase 3: Metadata generation.
    Generates SEO description, tags, and category using Gemini API quickly.
    """
    try:
        if not hasattr(config, "GEMINI_API_KEY") or not config.GEMINI_API_KEY:
            return {"seo_description": "", "tags": [], "category": "News"}

        model = genai.GenerativeModel("gemini-2.5-flash")
        prompt = f"""
        Analyze this news article titled "{title}".
        Generate the following in JSON format:
        1. "seo_description": A short, catchy 160-character SEO meta description.
        2. "tags": A list of 3-5 relevant WordPress tags (as strings).
        3. "category": The single most appropriate category (e.g., Politics, Technology, Business, Sports, Health, Entertainment, World News).

        Return ONLY valid JSON.
        
        TEXT:
        {text[:3000]}
        """

        response = model.generate_content(prompt)
        # Parse the JSON response
        import json
        import re

        raw_text = response.text
        # Clean up in case Gemini wraps in ```json ... ```
        raw_text = re.sub(r"```json\n|\n```|```", "", raw_text).strip()

        data = json.loads(raw_text)
        return data

    except Exception as e:
        log.error(f"Gemini API SEO Generation Error: {e}")
        import time
        if "429" in str(e):
            log.warning("Rate limit reached. Sleeping for 15 seconds before continuing.")
            time.sleep(15)
        return {"seo_description": "", "tags": [], "category": "News"}
