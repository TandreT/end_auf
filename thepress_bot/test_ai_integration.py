import asyncio
import os
import sys
import re
from typing import Dict, Any

# Add current dir to path
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from ai_rewriter import _parse_ai_output
from config import config

def test_parsing():
    print("Testing AI Output Parsing...")
    sample_output = """
TITLE: Apple Unveils the Future of Computing
BODY: This is the main body of the article. It contains multiple paragraphs.
The technology is revolutionary and will change everything.
SEO_DESC: Apple announces new computing platform that redefines the industry standards.
"""
    res = _parse_ai_output(sample_output, "Original Title")
    
    print(f"  Parsed Title: {res['new_title']}")
    print(f"  Parsed SEO: {res['seo_desc']}")
    
    if res['new_title'] == "Apple Unveils the Future of Computing":
        print("[OK] Title parsing success.")
    else:
        print("[!] Title parsing failed.")

    if "redefines the industry" in res['seo_desc']:
        print("[OK] SEO_DESC parsing success.")
    else:
        print("[!] SEO_DESC parsing failed.")

    if "main body" in res['new_body']:
        print("[OK] Body parsing success.")
    else:
        print("[!] Body parsing failed.")

async def test_prompts():
    print("\nTesting Prompt Formatting...")
    orig_body = "This is some original text about AI."
    rewritten_body = "This is the rewritten version."
    
    try:
        f_check_prompt = config.PROMPT_FACT_CHECK.replace("{original_body}", orig_body).replace("{rewritten_body}", rewritten_body)
        print(f"  Fact Check Prompt Preview: {f_check_prompt[:100]}...")
        if "{original_body}" not in f_check_prompt and "{rewritten_body}" not in f_check_prompt:
            print("[OK] Prompt formatting success.")
        else:
            print("[!] Prompt formatting failed (placeholders still exist).")
    except Exception as e:
        print(f"[ERROR] Prompt test failed: {e}")

if __name__ == "__main__":
    test_parsing()
    asyncio.run(test_prompts())
