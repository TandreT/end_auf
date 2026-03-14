"""
ThepressDe Auto-Journalist — Image Handler (Pro Edition)
Handles robust image processing via FLUX.1-schnell on HuggingFace with deterministic UI execution.
"""
import os
import asyncio
import uuid
import base64
import re
from typing import Optional

import httpx  # type: ignore
from playwright.async_api import async_playwright, expect  # type: ignore

from config import config, MASTER_PROFILE_DIR, UPLOADS_DIR, CHATGPT_URL  # type: ignore
from utils import log, retry, crop_image  # type: ignore
from browser_factory import create_stealth_context # type: ignore

ALLOWED_EXTENSIONS = {".jpg", ".jpeg", ".png", ".webp"}
MAX_IMAGE_SIZE = 5 * 1024 * 1024  # 5 MB

async def _download_image(url: str, save_path: str) -> bool:
    """Download an image from a URL using httpx."""
    try:
        async with httpx.AsyncClient(follow_redirects=True, timeout=20.0, headers={"User-Agent": config.USER_AGENT}) as client:
            response = await client.get(url)
            response.raise_for_status()
            if len(response.content) > MAX_IMAGE_SIZE or len(response.content) < 5000:
                return False
            with open(save_path, "wb") as f:
                f.write(response.content)
            crop_image(save_path)
            return True
    except:
        return False

async def _generate_chatgpt_image(query: str, save_path: str, input_image_path: Optional[str] = None) -> Optional[str]:
    """Fallback: Generates an image using ChatGPT (DALL-E) via Playwright UI automation."""
    async with async_playwright() as pw:
        context = await create_stealth_context(pw, MASTER_PROFILE_DIR)
        page = await context.new_page()

        try:
            log.info("Navigating to ChatGPT for DALL-E Fallback...")
            await page.goto(CHATGPT_URL, wait_until="domcontentloaded", timeout=60000)
            await asyncio.sleep(5)
            
            log.info("Locating ChatGPT input field...")
            textarea = None
            try:
                textarea = await page.wait_for_selector('[role="textbox"]', timeout=10000)
            except: pass

            if not textarea:
                try:
                    textarea = await page.query_selector('textarea[placeholder*="message"]')
                except: pass

            if not textarea:
                log.error("Could not find ChatGPT input field for image generation.")
                return None

            # Handle Image Upload if available
            if input_image_path and os.path.exists(input_image_path):
                log.info("Uploading reference image to ChatGPT...")
                try:
                    # Find file input directly (often hidden)
                    file_input = await page.query_selector("input[type='file']")
                    if file_input:
                        await file_input.set_input_files(input_image_path)
                    else:
                        # Try clicking the attach button first
                        attach_btn = await page.query_selector('button[aria-label*="Attach"], button[aria-label*="file"]')
                        if attach_btn:
                            async with page.expect_file_chooser() as fc_info:
                                await attach_btn.click()
                            file_chooser = await fc_info.value
                            await file_chooser.set_files(input_image_path)
                    
                    # Wait for upload to complete
                    await asyncio.sleep(5)
                    log.info("Reference image uploaded.")
                except Exception as e:
                    log.warning(f"Failed to upload reference image to ChatGPT: {e}")

            # Prepare and send prompt
            flux_prompt = f"{query}, {config.PROMPT_FLUX}"
            
            if input_image_path and os.path.exists(input_image_path):
                chatgpt_prompt = f"Please use the attached image as visual inspiration. Transform and generate a new, highly professional, realistic 16:9 thumbnail image based exactly on this style and prompt: '{flux_prompt}'. Do NOT include any text, words, or logos in the image."
            else:
                chatgpt_prompt = f"Please generate a highly professional, realistic 16:9 thumbnail image based exactly on this prompt: '{flux_prompt}'. Do NOT include any text, words, or logos in the image."
            
            await textarea.click()
            await textarea.fill(chatgpt_prompt)
            log.info("Prompt injected. Triggering generation...")
            
            await asyncio.sleep(1)
            send_btn = await page.query_selector('button[aria-label*="Send"], button[data-testid*="send"]')
            if send_btn and await send_btn.is_visible(): 
                await send_btn.click()
            else: 
                await page.keyboard.press("Enter")

            # Wait for DALL-E generation to complete
            log.info("Waiting for DALL-E image generation (this may take up to 2 minutes)...")
            
            # Look for an image generated by DALL-E
            # ChatGPT DALL-E images usually have specific classes or alt text
            start_time = asyncio.get_event_loop().time()
            img_src = None
            
            while (asyncio.get_event_loop().time() - start_time) < 120:
                await asyncio.sleep(5)
                # Look for newly added images in the chat that are likely DALL-E outputs
                # They often appear as buttons with images inside or images with alt text containing "Generated"
                images = await page.query_selector_all('img[alt*="Generated"], div[data-message-author-role="assistant"] img[src*="blob"]')
                
                if images:
                    # Get the last image (most recent)
                    img_src = await images[-1].get_attribute("src")
                    if img_src and ("data:image" in img_src or "blob:" in img_src or "files" in img_src):
                         break
            
            if not img_src:
                log.error("DALL-E generation timed out or no image found in response.")
                return None

            log.info("Extracting generated image from ChatGPT...")
            
            # Since ChatGPT images might be blobs or require authentication, the safest way is to take an element screenshot
            # Wait for image to fully load visually
            await asyncio.sleep(3)
            img_element = images[-1]
            await img_element.scroll_into_view_if_needed()
            await img_element.screenshot(path=save_path)
            
            # Optional: crop again to ensure clean borders
            crop_image(save_path)
            
            log.info("ChatGPT (DALL-E) Fallback Image successfully captured!")
            return save_path

        except Exception as e:
            log.error(f"ChatGPT fallback generation UI error: {e}")
            try: await page.screenshot(path="chatgpt_fallback_error.png")
            except: pass
            return None
        finally:
            await context.close()


async def _generate_flux_image(query: str, save_path: str, input_image_path: Optional[str] = None) -> Optional[str]:
    """Deterministic Playwright execution to bypass HF ZeroGPU API blocks."""
    async with async_playwright() as pw:
        context = await create_stealth_context(pw, MASTER_PROFILE_DIR)
        page = await context.new_page()

        try:
            log.info("Navigating to FLUX.2-klein-9B Space...")
            # Use domcontentloaded to avoid networkidle timeout
            await page.goto("https://huggingface.co/spaces/black-forest-labs/FLUX.2-klein-9B", wait_until="domcontentloaded", timeout=60000)
            
            log.info("Locating Gradio iframe...")
            # Fallback strategy for iframe resolution
            iframe_element = None
            for _ in range(15):
                iframe_handle = await page.query_selector("iframe[src*='hf.space'], #i-frame, .space-main iframe")
                if iframe_handle:
                    iframe_element = await iframe_handle.content_frame()
                    break
                await asyncio.sleep(2)
                
            target = iframe_element if iframe_element else page
            log.info(f"Interaction target established: {'iFrame' if iframe_element else 'Main Page'}")

            # 2. Fill the prompt securely using locator strategy
            log.info("Waiting for input field...")
            prompt_field = target.locator("textarea").first
            await prompt_field.wait_for(state="visible", timeout=20000)
            
            flux_prompt = f"{query}, {config.PROMPT_FLUX}"
            await prompt_field.fill(flux_prompt)
            log.info("Prompt injected.")

            # 3. Trigger Generation
            log.info("Triggering generation...")
            # Using get_by_role to be language/layout agnostic
            run_btn = target.get_by_role("button", name=re.compile(r"Run|Generate|Submit", re.IGNORECASE)).first
            if not await run_btn.is_visible():
                log.warning("Run button by role not found, trying fallback class...")
                run_btn = target.locator("button.primary").first
                
            await run_btn.click()
            log.info("Generation triggered.")

            # 4. Wait for the result deterministically
            log.info("Waiting for image rendering to complete...")
            
            # Gradio image output usually has a specific class or container
            # We wait for an image tag inside a container that is NOT the gallery/example thumbnail
            result_img = target.locator("div[data-testid='image'] img, .image-container img").last
            
            # Wait up to 3 minutes for generation (FLUX.2 is slow)
            await result_img.wait_for(state="visible", timeout=180000)
            
            # Additional small wait to ensure data url is fully populated
            await asyncio.sleep(2)
            
            # Get the image link
            href = await result_img.get_attribute("src")
            if not href:
                log.error("Image rendered but no src link found.")
                return None

            log.info("Extracting image data...")
            if href.startswith("data:image"):
                header, base_64_data = href.split(",", 1)
                with open(save_path, "wb") as f:
                    f.write(base64.b64decode(base_64_data))
            else:
                async with httpx.AsyncClient() as client:
                    r = await client.get(href)
                    with open(save_path, "wb") as f:
                        f.write(r.content)
            
            log.info("FLUX Image successfully captured!")
            return save_path

        except Exception as e:
            log.error(f"FLUX generation UI error: {e}")
            try: await page.screenshot(path="flux_debug_final.png")
            except: pass
            return None
        finally:
            await context.close()

@retry(attempts=2, delay=5.0)
async def get_image(image_url: Optional[str], search_query: str) -> Optional[str]:
    unique_id = str(uuid.uuid4().hex)
    temp_orig_path = os.path.join(UPLOADS_DIR, f"temp_orig_{unique_id}.jpg")
    final_path = os.path.join(UPLOADS_DIR, f"img_{unique_id}.jpg")

    original_exists = False
    if image_url:
        log.info("Processing source image...")
        original_exists = await _download_image(image_url, temp_orig_path)

    log.info("Initiating UI-based FLUX generation (Primary)...")
    flux_result = await _generate_flux_image(
        query=search_query, 
        save_path=final_path, 
        input_image_path=temp_orig_path if original_exists else None
    )

    if flux_result:
        if original_exists and os.path.exists(temp_orig_path):
            try: os.remove(temp_orig_path)
            except: pass
        return flux_result
        
    log.warning("FLUX generation failed. Initiating ChatGPT DALL-E Fallback (Secondary)...")
    chatgpt_result = await _generate_chatgpt_image(
        query=search_query, 
        save_path=final_path, 
        input_image_path=temp_orig_path if original_exists else None
    )
    
    if chatgpt_result:
        if original_exists and os.path.exists(temp_orig_path):
            try: os.remove(temp_orig_path)
            except: pass
        return chatgpt_result

    log.warning("Both FLUX and ChatGPT failed. Using original image as ultimate fallback.")
    return temp_orig_path if original_exists else None

