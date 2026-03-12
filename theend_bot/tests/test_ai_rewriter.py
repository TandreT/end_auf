import pytest
from unittest.mock import patch
from ai_rewriter import rewrite_article, fact_check, _parse_ai_output

@pytest.mark.asyncio
async def test_rewrite_article_chatgpt(monkeypatch):
    monkeypatch.setattr("ai_rewriter.config.AI_TOOL", "chatgpt")
    monkeypatch.setattr("ai_rewriter.config.PROMPT_ARTICLE", "dummy_prompt")

    async def mock_send_prompt(page, prompt):
        return """
        TITLE: Rewritten Title
        BODY: Rewritten Body that is long enough to pass the length check and not be flagged as too short or invalid.
        SEO_DESC: SEO Description
        TAGS: tag1, tag2
        """

    monkeypatch.setattr("ai_rewriter._send_prompt", mock_send_prompt)

    class MockPage:
        async def close(self): pass
        async def reload(self): pass
        async def goto(self, url, *args, **kwargs): pass
        async def wait_for_selector(self, *args, **kwargs): return True

    class MockContext:
        async def new_page(self): return MockPage()
        async def close(self): pass

    class MockBrowserManager:
        async def create_context(self, *args, **kwargs): return MockContext()

    monkeypatch.setattr("ai_rewriter.browser_manager", MockBrowserManager())

    res = await rewrite_article("Original Title", "Original Body")

    assert res is not None
    assert res["new_title"] == "Rewritten Title"
    assert "Rewritten Body" in res["new_body"]

@pytest.mark.asyncio
async def test_fact_check_chatgpt(monkeypatch):
    monkeypatch.setattr("ai_rewriter.config.AI_TOOL", "chatgpt")
    monkeypatch.setattr("ai_rewriter.config.PROMPT_FACT_CHECK", "dummy_prompt")

    async def mock_send_prompt(page, prompt):
        # Must be longer than 200 chars to pass the check!
        return "Fact checked body " * 50

    monkeypatch.setattr("ai_rewriter._send_prompt", mock_send_prompt)

    class MockPage:
        async def close(self): pass
        async def reload(self): pass
        async def goto(self, url, *args, **kwargs): pass
        async def wait_for_selector(self, *args, **kwargs): return True

    class MockContext:
        async def new_page(self): return MockPage()
        async def close(self): pass

    class MockBrowserManager:
        async def create_context(self, *args, **kwargs): return MockContext()

    monkeypatch.setattr("ai_rewriter.browser_manager", MockBrowserManager())

    res = await fact_check("Orig", "New")

    assert res == "Fact checked body " * 50

def test_parse_ai_output():
    # Test valid JSON response disguised in text
    response_json = """
    TITLE: New Title
    BODY: New Body text that is long enough so it doesn't get flagged as short and passes the two hundred character limit check easily to avoid any warnings from the bot parser logic. It really needs to be quite long to be accepted properly. We will make it very long.
    SEO_DESC: SEO
    TAGS: tag1, tag2
    """

    parsed = _parse_ai_output(response_json, "old")
    assert parsed["new_title"] == "New Title"
    assert "New Body text" in parsed["new_body"]
    assert parsed["seo_desc"] == "SEO"
