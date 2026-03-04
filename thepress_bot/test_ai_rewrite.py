import asyncio
import os
import sys

# Add project root to path
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from ai_rewriter import rewrite_article
from config import config
from state import State
from utils import log

async def test_ai():
    print("\n[STEP 1] Preparing Mock Article for AI...")
    original_title = "Bitcoin price hits new all-time high as ETFs see massive inflows"
    original_body = """
    Bitcoin surged to a new record high on Wednesday as institutional demand for spot cryptocurrency exchange-traded funds (ETFs) continues to accelerate. 
    The digital asset topped $90,000 for the first time, driven by significant trading volume on Wall Street. 
    Analysts suggest that the current momentum is supported by both retail and professional investors who view Bitcoin as a hedge against inflation.
    [[IMG_SRC:https://example.com/bitcoin.jpg]]
    The SEC's recent approval of several spot Bitcoin ETFs has been a major catalyst for this price action. 
    BlackRock's IBIT fund recorded its largest single-day inflow since its launch in January.
    """

    print(f"Original Title: {original_title}")
    print(f"AI Tool configured: {config.AI_TOOL}")

    print("\n[STEP 2] Launching AI Rewriter (Browser Automation)...")
    try:
        # We temporarily disable headless mode to see the magic happen
        config.HEADLESS_MODE = False 
        
        result = await rewrite_article(original_title, original_body)
        
        if result and result.get("new_body"):
            print("\n" + "="*50)
            print("SUCCESS: AI REWRITTEN CONTENT")
            print("="*50)
            print(f"NEW TITLE: {result['new_title']}")
            print(f"\nNEW BODY (First 300 chars):\n{result['new_body'][:300]}...")
            print(f"\nSEO DESCRIPTION: {result['seo_desc']}")
            
            if "[[IMG_SRC:" in result['new_body']:
                print("\nCHECK: Image placeholder preserved! [PASSED]")
            else:
                print("\nCHECK: Image placeholder lost. [FAILED]")
        else:
            print("\nFAILED: AI returned empty response. Check if you are logged in to " + config.AI_TOOL)
            
    except Exception as e:
        print(f"\nCRITICAL ERROR: {e}")

if __name__ == "__main__":
    asyncio.run(test_ai())
