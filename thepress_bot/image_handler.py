import os
import uuid
import httpx
import asyncio
import random
import shutil
from PIL import Image
from bs4 import BeautifulSoup
from paths import UPLOADS_DIR, USER_AGENT
from state import State
from utils import log, retry
from gradio_client import Client, handle_file

if not os.path.exists(UPLOADS_DIR):
    os.makedirs(UPLOADS_DIR, exist_ok=True)

ALLOWED_EXTENSIONS = {".jpg", ".jpeg", ".png", ".webp"}
MAX_IMAGE_SIZE = 5 * 1024 * 1024  # 5 MB


def optimize_image(image_path: str) -> str | None:
    """Resizes, crops edges to remove watermarks, and compresses the image."""
    try:
        from config import config
        with Image.open(image_path) as img:
            if img.mode in ("RGBA", "P"):
                img = img.convert("RGB")

            # Smart Crop
            crop_pct = getattr(config, "IMAGE_CROP_PCT", 5) / 100.0
            if crop_pct > 0:
                w, h = img.size
                left = int(w * crop_pct)
                top = int(h * crop_pct)
                right = w - int(w * crop_pct)
                bottom = h - int(h * (crop_pct * 1.5))
                img = img.crop((left, top, right, bottom))

            # Resize
            max_width = 1200
            if img.width > max_width:
                ratio = max_width / float(img.width)
                new_height = int((float(img.height) * float(ratio)))
                img = img.resize((max_width, new_height), Image.Resampling.LANCZOS)

            optimized_path = f"{os.path.splitext(image_path)[0]}_opt.jpg"
            img.save(optimized_path, "JPEG", quality=85, optimize=True)

        log.info(f"Image optimized: {optimized_path}")
        return optimized_path
    except Exception as e:
        log.warning(f"Image optimization failed: {e}")
        return image_path


async def _download_image(url: str, save_path: str) -> bool:
    if not url or not url.startswith("http"):
        return False
    try:
        async with httpx.AsyncClient(
            follow_redirects=True,
            timeout=20.0,
            headers={"User-Agent": USER_AGENT},
        ) as client:
            response = await client.get(url)
            response.raise_for_status()
            # Relaxed size check (at least 2KB for WebP/SVG icons)
            if len(response.content) < 2000:
                return False
            with open(save_path, "wb") as f:
                f.write(response.content)
            return True
    except Exception as exc:
        log.warning(f"Image download failed for {url}: {exc}")
        return False


async def _fast_html_search(query: str) -> str | None:
    try:
        search_url = f"https://html.duckduckgo.com/html/?q={query.replace(' ', '+')}+news+image+-logo"
        async with httpx.AsyncClient(timeout=15.0, headers={"User-Agent": USER_AGENT}) as client:
            resp = await client.get(search_url)
            if resp.status_code == 200:
                soup = BeautifulSoup(resp.text, "html.parser")
                for a in soup.find_all("a", href=True):
                    href = a["href"]
                    if (".jpg" in href.lower() or ".png" in href.lower()) and "http" in href:
                        return href
    except Exception:
        pass
    return None


async def process_image_with_flux(image_path: str, prompt: str) -> str:
    """
    Cleans image using FLUX model. 
    Note: Public spaces often change endpoints. We'll use a more generic approach.
    """
    log.info(f"Attempting FLUX Image Cleaning: {image_path}")

    try:
        from config import config
        
        def _run_flux():
            client_args = {"src": "black-forest-labs/FLUX.1-schnell"} # Klein might be down or private
            if hasattr(config, 'HF_TOKEN') and config.HF_TOKEN:
                client_args["hf_token"] = config.HF_TOKEN

            client = Client(**client_args)
            
            # Schnell is Text-to-Image. 
            # If we want to CLEAN an image, we actually need an In-Painting or I2I model.
            # For now, we will fallback if it's not a clear I2I space.
            return None # Placeholder for real I2I if found

        loop = asyncio.get_event_loop()
        result = await loop.run_in_executor(None, _run_flux)

        if result:
            # Logic to handle result path
            return result

    except Exception as e:
        log.debug(f"FLUX Skip (Queue/Endpoint): {e}")

    return image_path


@retry(attempts=2, delay=2.0)
async def get_image(image_url: str | None, search_query: str) -> str | None:
    unique_id = uuid.uuid4().hex[:8]
    raw_path = os.path.join(UPLOADS_DIR, f"raw_{unique_id}.jpg")
    final_path = None

    # 1. Download
    if image_url and await _download_image(image_url, raw_path):
        final_path = raw_path
    else:
        log.info(f"Searching fallback image for: {search_query}")
        fallback_url = await _fast_html_search(search_query)
        if fallback_url and await _download_image(fallback_url, raw_path):
            final_path = raw_path

    if not final_path:
        return None

    # 2. FLUX Cleaning (Optional/Experimental)
    # clean_path = await process_image_with_flux(final_path, search_query)
    
    # 3. Final Optimization & Crop
    opt_path = optimize_image(final_path)

    # Cleanup raw if optimized exists
    if opt_path and opt_path != final_path and os.path.exists(final_path):
        try: os.remove(final_path)
        except: pass

    return opt_path
