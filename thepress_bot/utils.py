"""
ThepressUSA Auto-Journalist - Utility Helpers
Fixed to avoid circular imports by using paths.py.
"""

import asyncio
import functools
import logging
import random
import sys
import os
from logging.handlers import RotatingFileHandler
from typing import Callable, Any, Set, List, Optional

from PIL import Image
from bs4 import BeautifulSoup

# Import from paths, NOT config
from paths import LOG_FILE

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

def crop_image(image_path: str, percent: int = 5) -> bool:
    """Crops the edges of an image to remove logos/text."""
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

            if img_cropped.mode in ("RGBA", "P"):
                img_cropped = img_cropped.convert("RGB")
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

def retry(attempts: int = 3, delay: float = 5.0) -> Callable:
    """Async retry decorator."""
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
            if last_exc: raise last_exc
        return wrapper
    return decorator

async def random_delay(min_s: float = 1.0, max_s: float = 3.0) -> None:
    await asyncio.sleep(random.uniform(min_s, max_s))

async def human_type(page: Any, selector: str, text: str) -> None:
    try:
        element = await page.wait_for_selector(selector, timeout=15000)
        if not element: return
        await element.click()
        for char in text:
            await page.keyboard.type(char)
            await asyncio.sleep(random.uniform(0.02, 0.15))
    except Exception as e:
        log.warning(f"Human typing failed: {e}")

async def random_mouse_move(page: Any) -> None:
    try:
        viewport = page.viewport_size or {"width": 1366, "height": 768}
        w, h = viewport["width"], viewport["height"]
        for _ in range(random.randint(3, 6)):
            x = random.randint(50, w - 50)
            y = random.randint(50, h - 50)
            await page.mouse.move(x, y, steps=random.randint(20, 45))
    except Exception:
        pass

async def humanize_behavior(page: Any) -> None:
    try:
        total_scrolls = random.randint(4, 8)
        for _ in range(total_scrolls):
            direction = 1 if random.random() > 0.1 else -0.3
            amount = random.randint(250, 750) * direction
            await page.evaluate(f"window.scrollBy({{top: {amount}, behavior: 'smooth'}})")
            await asyncio.sleep(random.uniform(1.5, 4.0))
            if random.random() > 0.5: await random_mouse_move(page)
    except Exception:
        pass
