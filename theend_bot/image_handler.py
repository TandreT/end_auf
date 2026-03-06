"""
ThepressDe Auto-Journalist — Image Handler
Downloads the original article image, or falls back to Bing Image Search.
"""
import os
import uuid
import httpx
import asyncio
from typing import Dict, List, Optional, Any
from playwright.async_api import async_playwright

from config import config, TEMP_IMAGE_PATH, UPLOADS_DIR
from utils import log, retry, random_delay, crop_image, humanize_behavior
from browser_manager import browser_manager

ALLOWED_EXTENSIONS = {".jpg", ".jpeg", ".png", ".webp"}
MAX_IMAGE_SIZE = 5 * 1024 * 1024  # 5 MB


async def _download_image(url: str, save_path: str) -> bool:
    """Download an image from a URL using httpx and crop it."""
    try:
        async with httpx.AsyncClient(
            follow_redirects=True,
            timeout=20.0,
            headers={"User-Agent": config.USER_AGENT},
        ) as client:
            response = await client.get(url)
            response.raise_for_status()

            content_type = response.headers.get("content-type", "")
            if "image" not in content_type and not url.lower().endswith(
                tuple(ALLOWED_EXTENSIONS)
            ):
                log.warning("URL does not appear to be an image: %s", content_type)
                return False

            if len(response.content) > MAX_IMAGE_SIZE:
                log.warning("Image too large (%d bytes), skipping", len(response.content))
                return False

            if len(response.content) < 5000: # Slightly larger threshold to avoid tiny icons
                log.warning("Image too small (%d bytes), likely a placeholder or icon", len(response.content))
                return False

            with open(save_path, "wb") as f:
                f.write(response.content)

            # Crop the image to remove potential logos/text at the edges
            crop_image(save_path)

            log.info("Image downloaded and processed: %s (%d bytes)", save_path, len(response.content))
            return True

    except Exception as exc:
        log.warning("Image download failed: %s", exc)
        return False


async def _search_bing_images(query: str) -> str | None:
    """Search Bing Images and return the first result's full-size URL."""
    context = await browser_manager.create_context(profile_type="scraper")
    try:
        page = await context.new_page()
        # Added filters to avoid logos and prefer photographic content
        clean_query = query.replace(' ', '+')
        search_url = f"https://www.bing.com/images/search?q={clean_query}+-logo+-guardian+-text+wallpaper&qft=+filterui:photo-photo+filterui:imagesize-large"
        log.info("Searching Bing Images: %s", search_url)
        await page.goto(search_url, wait_until="domcontentloaded", timeout=20000)
        await random_delay(2, 3)
        await humanize_behavior(page)

        # Get the first image thumbnail and extract src/data-src
        img = await page.query_selector(".mimg, img.mimg")

        if img:
            src = await img.get_attribute("src") or await img.get_attribute("data-src")
            if src and src.startswith("http"):
                log.info("Found Bing image: %s", src[:100])
                return src

        # Fallback: try to get images from the media URL
        images = await page.query_selector_all("a.iusc")
        if images:
            # These contain a JSON 'm' attribute with the media URL
            m_attr = await images[0].get_attribute("m")
            if m_attr:
                import json
                try:
                    data = json.loads(m_attr)
                    media_url = data.get("murl")
                    if media_url:
                        log.info("Found Bing media URL: %s", media_url[:100])
                        return media_url
                except json.JSONDecodeError:
                    pass

        log.warning("No images found on Bing")
        return None
    except Exception as e:
        log.error(f"Bing search failed: {e}")
        return None
    finally:
        await context.close()

async def _search_pinterest_images(query: str) -> str | None:
    """Search Pinterest for high-quality, clean images via Bing."""
    context = await browser_manager.create_context(profile_type="scraper")
    try:
        page = await context.new_page()
        # Search Pinterest specifically for cleaner images
        search_url = f"https://www.bing.com/images/search?q=site:pinterest.com+{query.replace(' ', '+')}"
        log.info("Searching Pinterest (via Bing): %s", search_url)
        await page.goto(search_url, wait_until="domcontentloaded", timeout=20000)
        await random_delay(2, 3)

        img = await page.query_selector(".mimg, img.mimg")
        if img:
            src = await img.get_attribute("src") or await img.get_attribute("data-src")
            if src and src.startswith("http"):
                log.info("Found Pinterest image: %s", src[:100])
                return src
        return None
    except Exception as e:
        log.error(f"Pinterest search failed: {e}")
        return None
    finally:
        await context.close()


async def process_image_with_flux(image_path: str, prompt: str = "A clean, high-quality, professional image. 4k resolution.") -> str | None:
    """Process an image using FLUX.2 on Hugging Face using exact user XPaths."""
    context = await browser_manager.create_context(profile_type="scraper")
    try:
        page = await context.new_page()
        url = "https://huggingface.co/spaces/black-forest-labs/FLUX.2-klein-9B"
        log.info("Opening Hugging Face Flux Space: %s", url)
        # Use 'domcontentloaded' instead of 'networkidle' as HF spaces have many analytics trackers
        await page.goto(url, wait_until="domcontentloaded", timeout=120000)
        await asyncio.sleep(5) # Wait a bit for the iframe to appear
        
        # 1. Find the Space iframe
        iframe_element = await page.wait_for_selector("iframe[src*='black-forest-labs-flux-2-klein-9b']", timeout=30000)
        frame = await iframe_element.content_frame()
        if not frame:
            log.error("Could not access Flux Space iframe.")
            return None

        # 2. Click on the image upload area
        upload_area_xpath = "xpath=/html/body/div[1]/div[1]/main/div[1]/div/div/div/div[2]/div[1]/div[2]"
        await frame.wait_for_selector(upload_area_xpath, timeout=20000)
        await frame.click(upload_area_xpath)
        
        # 3. Upload the image
        file_input = await frame.query_selector("input[type='file']")
        if not file_input:
            log.error("Could not find file input inside the Space.")
            return None
        log.info("Uploading image: %s", image_path)
        await file_input.set_input_files(image_path)
        await asyncio.sleep(3)
        
        # 4. Enter the prompt
        prompt_xpath = "xpath=/html/body/div[1]/div[1]/main/div[1]/div/div/div/div[2]/div[1]/div[1]/div/label/div/textarea"
        await frame.wait_for_selector(prompt_xpath, timeout=10000)
        await frame.fill(prompt_xpath, prompt)
        
        # 5. Click Run
        run_button_xpath = "xpath=/html/body/div[1]/div[1]/main/div[1]/div/div/div/div[2]/div[1]/div[1]/button"
        await frame.click(run_button_xpath)
        log.info("Flux generation started...")
        
        # 6. Wait for result and download
        download_link_xpath = "xpath=/html/body/div[1]/div[1]/main/div[1]/div/div/div/div[2]/div[2]/div/div[2]/div/a"
        
        # Wait for either the result area or the download link to become visible
        await frame.wait_for_selector(download_link_xpath, timeout=180000)
        
        async with page.expect_download(timeout=120000) as download_info:
            await frame.click(download_link_xpath)
        download = await download_info.value
        
        new_image_path = os.path.join(UPLOADS_DIR, f"flux_{os.path.basename(image_path)}")
        await download.save_as(new_image_path)
        log.info("Flux processed image downloaded: %s", new_image_path)
        
        return new_image_path
        
    except Exception as e:
        log.error(f"Flux automation failed: {e}")
        return None
    finally:
        await context.close()


@retry(attempts=2, delay=5.0)
async def get_image(image_url: str | None, search_query: str) -> str | None:
    """
    Get an image for the article:
    1. Try downloading the original image_url from the source article.
    2. Fallback: search Pinterest for high-quality images.
    3. Final Fallback: search Bing Images.
    """
    unique_filename = f"img_{uuid.uuid4().hex[:12]}.jpg"
    image_path = os.path.join(UPLOADS_DIR, unique_filename)

    # Option 1: Download original
    if image_url:
        log.info("Attempting to download original image: %s", image_url[:100])
        success = await _download_image(image_url, image_path)
        if success:
            return image_path

    # Option 2: Search Pinterest
    log.info("Falling back to Pinterest search for: %s", search_query[:80])
    pinterest_url = await _search_pinterest_images(search_query)
    if pinterest_url:
        success = await _download_image(pinterest_url, image_path)
        if success:
            return image_path

    # Option 3: Search Bing (General)
    log.info("Falling back to Bing Image Search for: %s", search_query[:80])
    bing_url = await _search_bing_images(f"{search_query} news")
    if bing_url:
        success = await _download_image(bing_url, image_path)
        if success:
            return image_path

    log.warning("Could not find any suitable image")
    return None
