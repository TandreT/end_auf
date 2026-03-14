import asyncio
import os
import re
from typing import Dict, Any, Optional, List
from playwright.async_api import async_playwright, BrowserContext, Page
from config import config, GEMINI_URL, CHATGPT_URL, MASTER_PROFILE_DIR
from browser_factory import create_stealth_context

from utils import log

async def _create_ai_context(pw: Any) -> BrowserContext:
    return await create_stealth_context(pw, MASTER_PROFILE_DIR)

async def _wait_for_ai_response(page: Page, timeout: int = 120) -> str:
    log.info("Waiting for AI response...")
    await asyncio.sleep(5)
    last_text = ""
    stable_count = 0
    max_checks = timeout // 2
    selectors = [
        ".prose", ".markdown", "[data-testid='chat-message-content']", 
        "message-content", "model-response", ".conversation-message",
        ".result-streaming", ".markdown-content"
    ]
    for _ in range(max_checks):
        await asyncio.sleep(2)
        try:
            current_text = ""
            for sel in selectors:
                elements = await page.query_selector_all(sel)
                if elements:
                    current_text = await elements[-1].inner_text()
                    if current_text: break
            
            if not current_text:
                current_text = await page.evaluate('''() => {
                    const el = document.querySelector('.prose, .markdown, [data-testid="chat-message-content"]');
                    return el ? el.innerText : '';
                }''')

            if current_text and len(current_text) > 10:
                if len(current_text) == len(last_text):
                    stable_count += 1
                    if stable_count >= 3: 
                        log.info(f"AI response stable. Length: {len(current_text)}")
                        return current_text
                else:
                    stable_count = 0
                    last_text = current_text
        except: continue
    return last_text

async def _send_prompt(page: Page, prompt: str) -> Optional[str]:
    # Self-Healing Selectors based on ARIA roles and standard HTML attributes
    textarea = None
    
    # Try multiple specific selectors known to work with ChatGPT/Gemini
    selectors = [
        '#prompt-textarea',
        '[role="textbox"]',
        'textarea[placeholder*="message"]',
        'textarea[placeholder*="Ask"]',
        '[contenteditable="true"]',
        '.ProseMirror'
    ]
    
    for sel in selectors:
        try:
            textarea = await page.wait_for_selector(sel, timeout=5000)
            if textarea:
                log.info(f"Found input field with selector: {sel}")
                break
        except: continue

    if not textarea: 
        log.error("Could not find any AI input field using self-healing selectors.")
        try: await page.screenshot(path="ai_input_error.png")
        except: pass
        return None
        
    try:
        # Ensure field is focused and clear it
        await textarea.click()
        await page.keyboard.press("Control+A")
        await page.keyboard.press("Backspace")
        
        # Fill the prompt (using type for better simulation)
        await page.keyboard.insert_text(prompt)
            
        await asyncio.sleep(1)
        
        # Self-Healing Submit Button
        send_btn_selectors = [
            'button[aria-label*="Send"]',
            'button[data-testid*="send"]',
            '[aria-label="Send message"]',
            'button:has(svg)',
            '#send-button'
        ]
        
        sent = False
        for sel in send_btn_selectors:
            try:
                btn = await page.query_selector(sel)
                if btn and await btn.is_visible() and await btn.is_enabled():
                    await btn.click()
                    sent = True
                    break
            except: continue
            
        if not sent:
            log.info("Send button not found or invisible, pressing Enter")
            await page.keyboard.press("Enter")
            
        return await _wait_for_ai_response(page)
    except Exception as e: 
        log.error(f"Error in _send_prompt: {e}")
        return None

def _parse_ai_output(output: str, original_title: str) -> Dict[str, Any]:
    res = {"new_title": original_title, "new_body": "", "seo_desc": "", "tags": []}
    if not output: return res
    
    log.info(f"Parsing AI output (length: {len(output)})")
    
    # Clean up standard AI conversational filler
    clean_output = re.sub(r'^(Sure|Certainly|Okay|Here is the rewritten article).*?:\s*', '', output, flags=re.IGNORECASE | re.DOTALL)
    
    # Try parsing strict XML tags first
    title_match = re.search(r'<title>(.*?)</title>', clean_output, re.S | re.I)
    body_match = re.search(r'<body>(.*?)</body>', clean_output, re.S | re.I)
    seo_match = re.search(r'<seo>(.*?)</seo>', clean_output, re.S | re.I)
    
    if title_match:
        res["new_title"] = title_match.group(1).strip()
    
    if body_match and len(body_match.group(1).strip()) > 200:
        res["new_body"] = body_match.group(1).strip()
        if seo_match: res["seo_desc"] = seo_match.group(1).strip()
        return res
    
    log.info("BODY tag not found or too short, but output is substantial. Using full output as body.")
        
    # Fallback to old regex patterns if tags fail
    patterns = {
        "new_title": [
            r"TITLE:\s*(.*?)(?=\s+(?:BODY|SEO_DESC|TAGS|STRUCTURE|SUMMARY|CONTENT):|$)",
            r"HEADLINE:\s*(.*?)(?=\s+(?:BODY|SEO_DESC|TAGS|STRUCTURE|SUMMARY|CONTENT):|$)",
            r"^# (.*?)$",
            r"^\*\*Title:\*\*\s*(.*?)$"
        ],
        "new_body": [
            r"BODY:\s*(.*?)(?=\s+(?:SEO_DESC|TAGS|STRUCTURE|SUMMARY|DESCRIPTION):|$)",
            r"CONTENT:\s*(.*?)(?=\s+(?:SEO_DESC|TAGS|STRUCTURE|SUMMARY|DESCRIPTION):|$)",
            r"^\*\*Body:\*\*\s*(.*?)(?=\s+(?:SEO_DESC|TAGS|STRUCTURE|SUMMARY|DESCRIPTION):|$)"
        ],
        "seo_desc": [
            r"SEO_DESC:\s*(.*?)(?=\s+(?:TAGS|STRUCTURE|SUMMARY|KEYWORDS):|$)",
            r"DESCRIPTION:\s*(.*?)(?=\s+(?:TAGS|STRUCTURE|SUMMARY|KEYWORDS):|$)",
            r"^\*\*SEO Description:\*\*\s*(.*?)$"
        ]
    }
    
    for key, p_list in patterns.items():
        for p in p_list:
            match = re.search(p, clean_output, re.S | re.I | re.M)
            if match:
                res[key] = match.group(1).strip()
                break
    
    if not res["new_body"] or len(res["new_body"]) < 50:
        if len(clean_output) > 50:
            res["new_body"] = clean_output

    return res

async def rewrite_article(original_title: str, original_body: str) -> Optional[Dict[str, Any]]:
    if not config.PROMPT_ARTICLE: return None
    async with async_playwright() as pw:
        context = await _create_ai_context(pw)
        try:
            page = await context.new_page()
            url = GEMINI_URL if config.AI_TOOL.lower() == "gemini" else CHATGPT_URL
            await page.goto(url, wait_until="domcontentloaded", timeout=60000)
            await asyncio.sleep(5)
            
            # Enforce Strict XML formatting to guarantee parsing success
            strict_formatting_rules = "\n\nCRITICAL RULE: You MUST return your answer wrapped exactly in these XML tags, with no other text before or after:\n<title>Your generated headline here</title>\n<body>Your full rewritten article here</body>\n<seo>Your SEO meta description here</seo>"
            
            final_prompt = config.PROMPT_ARTICLE.replace("{original_title}", original_title).replace("{original_body}", original_body[:8000])
            final_prompt += strict_formatting_rules
            
            output = await _send_prompt(page, final_prompt)
            if not output: return None
            return _parse_ai_output(output, original_title)
        finally:
            await context.close()

async def fact_check(orig: str, rew: str) -> str:
    if not config.PROMPT_FACT_CHECK: return rew
    async with async_playwright() as pw:
        context = await _create_ai_context(pw)
        try:
            page = await context.new_page()
            url = GEMINI_URL if config.AI_TOOL.lower() == "gemini" else CHATGPT_URL
            await page.goto(url, wait_until="domcontentloaded", timeout=60000)
            
            final_prompt = config.PROMPT_FACT_CHECK.replace("{original_body}", orig[:5000]).replace("{rewritten_body}", rew[:5000])
            output = await _send_prompt(page, final_prompt)
            return output if output and len(output) > 300 else rew
        finally:
            await context.close()
