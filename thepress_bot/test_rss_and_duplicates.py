import asyncio
import os
import sys

# Add project root to path
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from state import State
from scraper import get_article_candidates
from utils import log

async def test_rss_logic():
    state = State()
    print("\n[STEP 1] Testing RSS Fetching (Topic: WORLD)...")
    
    # Try to get candidates
    candidates = await get_article_candidates("WORLD", state)
    
    if candidates:
        print(f"SUCCESS: Found {len(candidates)} candidates.")
        first = candidates[0]
        print(f"Sample Article: {first['title']}")
        print(f"Decoded URL: {first['url']}")
        
        print("\n[STEP 2] Testing Semantic Duplicate Logic...")
        test_title = first['title']
        
        # Manually add a similar title to history to test logic
        # If title is "Trump wins election", we test with "Donald Trump wins US election"
        fake_similar_title = test_title.replace("a", "e") # Just a slight change
        print(f"Original: {test_title}")
        
        # Test 1: Should be false now
        is_dup = state.is_duplicate_topic(test_title)
        print(f"Is duplicate (before adding)? {is_dup}")
        
        # Add to history
        state.record_published_url("https://test.com/1", test_title)
        
        # Test 2: Exact match
        is_dup_exact = state.is_duplicate_topic(test_title)
        print(f"Is duplicate (exact match)? {is_dup_exact}")
        
        # Test 3: Semantic match (slightly different title)
        words = test_title.split()
        if len(words) > 3:
            semantic_test = "Breaking: " + " ".join(words[1:])
            is_dup_semantic = state.is_duplicate_topic(semantic_test)
            print(f"Testing semantic match with: '{semantic_test}'")
            print(f"Is duplicate (semantic)? {is_dup_semantic}")
            
    else:
        print("FAILED: No candidates found. Check internet or Google News RSS.")

if __name__ == "__main__":
    asyncio.run(test_rss_logic())
