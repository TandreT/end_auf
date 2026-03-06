import asyncio
import os
import re
from typing import Dict, Any, Optional, List
from playwright.async_api import async_playwright, BrowserContext, Page
from config import config, GEMINI_URL, CHATGPT_URL

from utils import log

async def _create_ai_context(pw: Any) -> BrowserContext:
    user_data_dir = os.path.join(os.path.dirname(os.path.abspath(__file__)), "browser_profiles", "ai_sessions")
    return await pw.chromium.launch_persistent_context(
        user_data_dir, 
        headless=config.HEADLESS_MODE, 
        user_agent=config.USER_AGENT,
        args=["--disable-blink-features=AutomationControlled", "--no-sandbox"],
        ignore_default_args=["--enable-automation"],
        viewport={"width": 1366, "height": 768}
    )

async def _wait_for_ai_response(page: Page, timeout: int = 120) -> str:
    log.info("Waiting for AI response...")
    await asyncio.sleep(5)
    last_text = ""
    stable_count = 0
    max_checks = timeout // 2
    selectors = [".prose", ".markdown", "[data-testid='chat-message-content']", "message-content", "model-response"]
    for _ in range(max_checks):
        await asyncio.sleep(2)
        try:
            current_text = ""
            for sel in selectors:
                elements = await page.query_selector_all(sel)
                if elements:
                    current_text = await elements[-1].inner_text()
                    if current_text: break
            if current_text and len(current_text) > 10:
                if len(current_text) == len(last_text):
                    stable_count += 1
                    if stable_count >= 3: return current_text
                else:
                    stable_count = 0
                    last_text = current_text
        except: continue
    return last_text

async def _send_prompt(page: Page, prompt: str) -> Optional[str]:
    selectors = ["#prompt-textarea", "textarea", "[contenteditable='true']", "[role='textbox']"]
    textarea = None
    for sel in selectors:
        try:
            textarea = await page.wait_for_selector(sel, timeout=10000)
            if textarea: break
        except: continue
    if not textarea: return None
    try:
        await textarea.click()
        await page.keyboard.insert_text(prompt)
        await asyncio.sleep(1)
        send_btn = await page.query_selector("button[data-testid='send-button'], button[aria-label*='Send']")
        if send_btn and await send_btn.is_visible(): await send_btn.click()
        else: await page.keyboard.press("Enter")
        return await _wait_for_ai_response(page)
    except: return None

def _parse_ai_output(output: str, original_title: str) -> Dict[str, Any]:
    res = {"new_title": original_title, "new_body": "", "seo_desc": "", "tags": []}
    if not output: return res
    
    log.info(f"Parsing AI output (length: {len(output)})")
    
    # Pre-clean: Remove common AI conversational filler at start/end
    clean_output = re.sub(r'^(Sure|Certainly|Okay|Here is the rewritten article).*?:\s*', '', output, flags=re.IGNORECASE | re.DOTALL)
    
    # Patterns for extraction - more robust regex
    patterns = {
        "new_title": [
            r"TITLE:\s*(.*?)(?=\s+(?:BODY|SEO_DESC|TAGS|STRUCTURE):|$)",
            r"HEADLINE:\s*(.*?)(?=\s+(?:BODY|SEO_DESC|TAGS|STRUCTURE):|$)",
            r"^# (.*?)$" # Support for markdown H1
        ],
        "new_body": [
            r"BODY:\s*(.*?)(?=\s+(?:SEO_DESC|TAGS|STRUCTURE|SUMMARY):|$)",
            r"CONTENT:\s*(.*?)(?=\s+(?:SEO_DESC|TAGS|STRUCTURE|SUMMARY):|$)"
        ],
        "seo_desc": [
            r"SEO_DESC:\s*(.*?)(?=\s+(?:TAGS|STRUCTURE|SUMMARY):|$)",
            r"DESCRIPTION:\s*(.*?)(?=\s+(?:TAGS|STRUCTURE|SUMMARY):|$)",
            r"SUMMARY:\s*(.*?)(?=\s+(?:TAGS|STRUCTURE):|$)"
        ]
    }
    
    for key, p_list in patterns.items():
        for p in p_list:
            match = re.search(p, clean_output, re.S | re.I | re.M)
            if match:
                res[key] = match.group(1).strip()
                break
    
    # Post-processing and fallbacks
    if not res["new_body"] or len(res["new_body"]) < 200:
        # If no BODY tag found by regex, but output is long, use the whole cleaned output
        if len(clean_output) > 500:
            log.info("BODY tag not found or too short, but output is substantial. Using full output as body.")
            # Remove the title from the body if it's there
            body_candidate = clean_output
            if res["new_title"] and res["new_title"] in body_candidate:
                body_candidate = body_candidate.replace(res["new_title"], "").strip()
            res["new_body"] = body_candidate
        
    # Final clean up: Remove any remaining tags like "BODY:", "TITLE:", "SEO_DESC:" from the content
    for tag in ["BODY:", "TITLE:", "SEO_DESC:", "HEADLINE:", "CONTENT:", "DESCRIPTION:"]:
        res["new_body"] = re.sub(f"^{tag}", "", res["new_body"], flags=re.I | re.M).strip()
        res["new_title"] = re.sub(f"^{tag}", "", res["new_title"], flags=re.I | re.M).strip()
            
    # Clean up markdown artifacts from titles
    res["new_title"] = re.sub(r'^#+\s*', '', res["new_title"]).strip('* ')
    
    # Validation: if body is still too small, only then warn
    if len(res["new_body"]) < 200:
        log.warning(f"Parsed AI body is still very short ({len(res['new_body'])}). Output might be invalid.")

    return res

async def rewrite_article(original_title: str, original_body: str) -> Optional[Dict[str, Any]]:
    if not config.PROMPT_ARTICLE: return None
    async with async_playwright() as pw:
        context = None
        try:
            context = await _create_ai_context(pw)
            page = await context.new_page()
            url = GEMINI_URL if config.AI_TOOL.lower() == "gemini" else CHATGPT_URL
            await page.goto(url, wait_until="domcontentloaded", timeout=60000)
            
            # Use the article prompt as the primary template
            final_prompt = config.PROMPT_ARTICLE
            
            # If the user has defined separate title/seo prompts and they aren't already integrated
            if config.PROMPT_TITLE and "{original_title}" in config.PROMPT_TITLE and "TITLE:" not in final_prompt:
                final_prompt += "\n\n" + config.PROMPT_TITLE
            if config.PROMPT_SEO and "{original_body}" in config.PROMPT_SEO and "SEO_DESC:" not in final_prompt:
                final_prompt += "\n\n" + config.PROMPT_SEO
                
            final_prompt = final_prompt.replace("{original_title}", original_title).replace("{original_body}", original_body[:8000])
            
            output = await _send_prompt(page, final_prompt)
            if not output: return None
            return _parse_ai_output(output, original_title)
        except Exception as e:
            log.error("Rewrite failed: " + str(e))
            return None
        finally:
            if context: await context.close()

async def fact_check(orig: str, rew: str) -> str:
    if not config.PROMPT_FACT_CHECK: return rew
    log.info("Starting AI Fact Check...")
    async with async_playwright() as pw:
        context = None
        try:
            context = await _create_ai_context(pw)
            page = await context.new_page()
            url = GEMINI_URL if config.AI_TOOL.lower() == "gemini" else CHATGPT_URL
            await page.goto(url, wait_until="domcontentloaded", timeout=60000)
            
            final_prompt = config.PROMPT_FACT_CHECK.replace("{original_body}", orig[:5000]).replace("{rewritten_body}", rew[:5000])
            output = await _send_prompt(page, final_prompt)
            if not output or len(output) < 300: 
                log.warning("Fact check failed or returned too little text. Using original rewrite.")
                return rew
            return output
        except Exception as e:
            log.error("Fact check failed: " + str(e))
            return rew
        finally:
            if context: await context.close()
