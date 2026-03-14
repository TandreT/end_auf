import re
import asyncio
import random
import logging
from bs4 import BeautifulSoup

# Setup Logging
logging.basicConfig(level=logging.INFO, format='%(asctime)s - %(levelname)s - %(message)s')
log = logging.getLogger("ThePressBot")

def clean_text(html_content: str) -> str:
    """Cleans HTML and leaves only meaningful text."""
    # If the content is already text, BeautifulSoup will handle it gracefully
    soup = BeautifulSoup(html_content, "html.parser")
    # Remove scripts, styles, and non-article elements
    for tag in soup(["script", "style", "nav", "footer", "header", "aside", "form", "button"]):
        tag.decompose()

    text = soup.get_text(separator='\n')
    # Remove extra whitespace and normalized lines
    text = re.sub(r'\n\s*\n+', '\n\n', text)
    text = re.sub(r' +', ' ', text)
    return text.strip()

async def humanize_behavior(page):
    """Simulates human browsing behavior: scrolling and random pauses."""
    try:
        # Random scroll down
        for _ in range(random.randint(2, 5)):
            scroll_amount = random.randint(300, 800)
            await page.mouse.wheel(0, scroll_amount)
            await asyncio.sleep(random.uniform(0.8, 2.5))
        
        # Occasional scroll up
        if random.random() > 0.7:
            await page.mouse.wheel(0, -400)
            await asyncio.sleep(1)
            
        # Random mouse move
        await page.mouse.move(random.randint(100, 800), random.randint(100, 600))
    except: pass

def retry(attempts=3, delay=2.0):
    """Decorator for retrying async functions."""
    def decorator(func):
        async def wrapper(*args, **kwargs):
            last_error = None
            for i in range(attempts):
                try:
                    return await func(*args, **kwargs)
                except Exception as e:
                    last_error = e
                    log.warning(f"Attempt {i+1} failed for {func.__name__}: {e}")
                    if i < attempts - 1:
                        await asyncio.sleep(delay * (i + 1)) # Exponential backoff
            log.error(f"All {attempts} attempts failed for {func.__name__}")
            return None
        return wrapper
    return decorator

def crop_image(image_path: str):
    """Placeholder for image cropping logic if needed."""
    # This would typically use PIL to crop edges to remove watermarks
    pass

def random_delay(min_sec=1, max_sec=3):
    """Simple async delay."""
    return asyncio.sleep(random.uniform(min_sec, max_sec))
