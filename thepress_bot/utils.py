"""
ThepressDe Auto-Journalist ╨▓╨ВтԱЭ Utility Helpers
Logging, retries, delays, and Human-Behavioral simulation.
"""
import asyncio
import functools
import logging
import random
import sys
import os
from logging.handlers import RotatingFileHandler
from typing import Callable, Any, Set, List, Optional

from PIL import Image, UnidentifiedImageError
from bs4 import BeautifulSoup

from config import LOG_FILE

# ╨▓тАЭ╨В╨▓тАЭ╨В╨▓тАЭ╨В Logging ╨▓тАЭ╨В╨▓тАЭ╨В╨▓тАЭ╨В
def setup_logger() -> logging.Logger:
    """Configure and return the application logger."""
    logger = logging.getLogger("thepress_bot")
    if logger.handlers:
        return logger

    logger.setLevel(logging.DEBUG)
    fmt = logging.Formatter(
        "%(asctime)s | %(levelname)-7s | %(message)s",
        datefmt="%Y-%m-%d %H:%M:%S",
    )

    try:
        fh = RotatingFileHandler(
            LOG_FILE, maxBytes=5 * 1024 * 1024, backupCount=3, encoding="utf-8"
        )
        fh.setFormatter(fmt)
        logger.addHandler(fh)
    except Exception as e:
        print(f"Warning: Could not set up file logger: {e}", file=sys.stderr)

    ch = logging.StreamHandler(sys.stdout)
    ch.setLevel(logging.INFO)
    ch.setFormatter(fmt)
    logger.addHandler(ch)

    return logger

log = setup_logger()

# ╨▓тАЭ╨В╨▓тАЭ╨В╨▓тАЭ╨В Image Processing ╨▓тАЭ╨В╨▓тАЭ╨В╨▓тАЭ╨В
def crop_image(image_path: str, percent: Optional[int] = None) -> bool:
    """
    Crops the edges of an image by a certain percentage to remove logos/text.
    Uses atomic saving to prevent file corruption.
    """
    if percent is None:
        try:
            from config import config
            percent = config.IMAGE_CROP_PCT
        except:
            percent = 5

    if not os.path.exists(image_path):
        return False

    tmp_path = f"{image_path}.tmp"
    try:
        with Image.open(image_path) as img:
            img.load()
            width, height = img.size
            
            left = int(width * percent / 100)
            top = int(height * percent / 100)
            right = int(width * (100 - percent) / 100)
            bottom = int(height * (100 - (percent * 1.5)) / 100)

            if right <= left or bottom <= top:
                return False

            img_cropped = img.crop((left, top, right, bottom))
            
            if img_cropped.mode in ('RGBA', 'P'):
                img_cropped = img_cropped.convert('RGB')
            img_cropped.save(tmp_path, format="JPEG", quality=95)
            
        os.replace(tmp_path, image_path)
        log.info(f"Image cropped by {percent}%: {image_path}")
        return True
    except Exception as e:
        log.error(f"Failed to crop image {image_path}: {e}")
    finally:
        if os.path.exists(tmp_path):
            try:
                os.remove(tmp_path)
            except OSError:
                pass
    return False

# ╨▓тАЭ╨В╨▓тАЭ╨В╨▓тАЭ╨В Retry Decorator ╨▓тАЭ╨В╨▓тАЭ╨В╨▓тАЭ╨В
def retry(attempts: int = 3, delay: float = 5.0) -> Callable:
    """Async retry decorator with exponential back-off."""
    def decorator(func: Callable) -> Callable:
        @functools.wraps(func)
        async def wrapper(*args: Any, **kwargs: Any) -> Any:
            last_exc = None
            for attempt in range(1, attempts + 1):
                try:
                    return await func(*args, **kwargs)
                except asyncio.CancelledError:
                    raise
                except Exception as exc:
                    last_exc = exc
                    wait = delay * attempt
                    log.warning(
                        "[%s] failed (attempt %d/%d): %s - retrying in %.1fs",
                        func.__name__, attempt, attempts, exc, wait
                    )
                    await asyncio.sleep(wait)
            log.error("[%s] failed after %d attempts", func.__name__, attempts)
            if last_exc:
                raise last_exc
        return wrapper
    return decorator

# ╨▓тАЭ╨В╨▓тАЭ╨В╨▓тАЭ╨В Random Delay ╨▓тАЭ╨В╨▓тАЭ╨В╨▓тАЭ╨В
async def random_delay(min_s: float = 1.0, max_s: float = 3.0) -> None:
    """Sleep for a random duration (anti-bot measure)."""
    duration = random.uniform(min_s, max_s)
    log.debug("Random delay: %.1fs", duration)
    await asyncio.sleep(duration)

# ╨▓тАЭ╨В╨▓тАЭ╨В╨▓тАЭ╨В HTML Text Cleaning ╨▓тАЭ╨В╨▓тАЭ╨В╨▓тАЭ╨В
REMOVE_TAGS: Set[str] = {
    "nav", "header", "footer", "aside", "figcaption",
    "script", "style", "iframe", "form", "button", "svg",
    "noscript", "ads", "advertisement", "label", "input",
}

REMOVE_CLASSES: Set[str] = {
    "ad", "ads", "advert", "advertisement",
    "related", "sidebar", "comment", "comments", "newsletter",
    "popup", "modal", "cookie", "banner", "author-bio",
    "tags", "meta", "recommend", "links", "nav-links",
}

CLEANUP_PHRASES: List[str] = [
    "Read more:", "Subscribe to", "Image copyright",
    "ADVERTISEMENT", "Source:", "Click here to", "Original article"
]

def clean_text(html: str) -> str:
    """
    Strip ads, navigation, and junk from raw HTML safely.
    """
    if not html: return ""

    try:
        soup = BeautifulSoup(html, "html.parser")

        for tag_name in REMOVE_TAGS:
            for tag in soup.find_all(tag_name):
                tag.decompose()

        for el in soup.find_all(True):
            attrs = getattr(el, "attrs", None)
            if attrs:
                class_val = attrs.get("class", [])
                classes = " ".join(class_val) if isinstance(class_val, list) else str(class_val)
                el_id = str(attrs.get("id", ""))
                combined = f"{classes} {el_id}".lower()
                if any(kw in combined for kw in REMOVE_CLASSES):
                    el.decompose()

        paragraphs: List[str] = []
        # Try both p and div tags that might contain text
        for tag in soup.find_all(["p", "div"]):
            # If it's a div, it shouldn't have other block-level children to be considered a paragraph
            if tag.name == "div":
                if tag.find(["p", "div", "article", "section"]):
                    continue
            
            text = tag.get_text(strip=True)
            if len(text) > 40 or "[[IMG_" in text:
                if not any(phrase.lower() in text.lower() for phrase in CLEANUP_PHRASES):     
                    paragraphs.append(text)

        if not paragraphs:
            # Fallback: just get all text if we still have nothing
            log.debug("No paragraphs found with standard selectors, trying broad extraction")
            for tag in soup.find_all(True):
                if tag.name in ["script", "style", "nav", "header", "footer"]: continue
                text = tag.get_text(strip=True)
                if len(text) > 100 and not tag.find(["p", "div"]):
                    paragraphs.append(text)

        seen = set()
        unique_paragraphs = []
        for p in paragraphs:
            if p not in seen:
                if len(p) > 10:
                    unique_paragraphs.append(p)
                    seen.add(p)

        return "\n\n".join(unique_paragraphs)
    except Exception as e:
        log.error(f"HTML cleaning error: {e}")
        return ""

# в”Ђв”Ђв”Ђв”Ђв”Ђв”Ђв”Ђв”Ђв”Ђв”Ђв”Ђв”Ђ Humanized Interaction Helpers в”Ђв”Ђв”Ђв”Ђв”Ђв”Ђв”Ђв”Ђв”Ђв”Ђв”Ђв”Ђ
async def human_type(page: Any, selector: str, text: str) -> None:
    """Type text into an element with variable speeds."""
    try:
        element = await page.wait_for_selector(selector, timeout=15000)
        if not element: return
        await element.click()
        for char in text:
            await page.keyboard.type(char)
            await asyncio.sleep(random.uniform(0.02, 0.15)) # Slightly more variable
    except Exception as e:
        log.warning(f"Human typing failed for {selector}: {e}")
        try: await page.fill(selector, text)
        except: pass

async def random_mouse_move(page: Any) -> None:
    """Simulate realistic mouse movement with curves and pauses."""
    try:
        viewport = page.viewport_size or {"width": 1366, "height": 768}
        w, h = viewport['width'], viewport['height']
        
        # Start from current or random point
        for _ in range(random.randint(3, 6)):
            x = random.randint(50, w - 50)
            y = random.randint(50, h - 50)
            # steps creates a smoother motion
            await page.mouse.move(x, y, steps=random.randint(20, 45))
            
            # Occasional small "jitter" or hover
            if random.random() > 0.7:
                await asyncio.sleep(random.uniform(0.2, 0.8))
                await page.mouse.move(x + random.randint(-5, 5), y + random.randint(-5, 5), steps=5)
    except: pass

async def humanize_behavior(page: Any) -> None:
    """
    Advanced human-like interaction:
    1. Reads at human speed (pauses while scrolling).
    2. Moves mouse in non-linear ways.
    3. Randomly hovers over elements.
    """
    log.info("Simulating advanced human behavior on %s...", page.url[:60])
    try:
        # 1. Realistic Scrolling (Simulation of reading)
        total_scrolls = random.randint(4, 8)
        for i in range(total_scrolls):
            # Most scrolls are down, some small scrolls up
            direction = 1 if random.random() > 0.1 else -0.3
            amount = random.randint(250, 750) * direction
            
            # Smooth scroll
            await page.evaluate(f"window.scrollBy({{top: {amount}, behavior: 'smooth'}})")
            
            # Reading pause: humans pause more as they go deeper
            await asyncio.sleep(random.uniform(1.5, 4.0))
            
            # Occasional mouse move while "reading"
            if random.random() > 0.5:
                await random_mouse_move(page)

        # 2. Random hover over some links/images to look curious
        elements = await page.query_selector_all("p, h2, a, img")
        if elements:
            for _ in range(random.randint(1, 3)):
                target = random.choice(elements)
                try:
                    box = await target.bounding_box()
                    if box:
                        await page.mouse.move(box['x'] + box['width']/2, box['y'] + box['height']/2, steps=25)
                        await asyncio.sleep(random.uniform(0.5, 1.5))
                except: pass

        await asyncio.sleep(random.uniform(1, 2))
    except Exception as e:
        log.debug("Humanize behavior non-critical failure: %s", e)
