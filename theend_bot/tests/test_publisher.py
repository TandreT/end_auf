import pytest
import os
import httpx
from publisher import publish_article, process_content_markers

@pytest.mark.asyncio
async def test_process_content_markers():
    content = "Test [[IMG_1]] end."
    inline_images = ["http://img.com/1.jpg"]

    # Needs mock for upload_image
    from unittest.mock import patch
    with patch("publisher.upload_image", return_value=123):
        with patch("publisher.get_wp_media_url", return_value="http://wp.com/1.jpg"):
            res = await process_content_markers(content, inline_images)
            assert "Test" in res
            assert "http://wp.com/1.jpg" in res
            assert "[[IMG_1]]" not in res

@pytest.mark.asyncio
async def test_publish_article(monkeypatch):
    class MockResponse:
        def __init__(self, json_data, status_code=200):
            self._json = json_data
            self.status_code = status_code
            self.is_success = status_code < 400
        def json(self): return self._json
        def raise_for_status(self): pass

    class MockClient:
        async def __aenter__(self): return self
        async def __aexit__(self, exc_type, exc, tb): pass

        async def post(self, url, **kwargs):
            if "media" in url:
                return MockResponse({"id": 123, "source_url": "http://img.com"})
            if "posts" in url:
                return MockResponse({"link": "http://wp.com/new-post", "id": 1})
            return MockResponse({"id": 99}) # tag creation

    monkeypatch.setattr("httpx.AsyncClient", MockClient)
    monkeypatch.setattr("publisher.config.WORDPRESS_URL", "http://wp.com")
    monkeypatch.setattr("publisher.config.WP_USERNAME", "admin")
    monkeypatch.setattr("publisher.config.WP_APP_PASSWORD", "pass")

    # Mock file read and OS path
    from unittest.mock import mock_open
    monkeypatch.setattr("builtins.open", mock_open(read_data=b"dummy"))
    monkeypatch.setattr("os.path.exists", lambda x: True)
    monkeypatch.setattr("os.path.basename", lambda x: "dummy.jpg")

    # Mock get_recent_posts
    async def mock_get_recent_posts(): return []
    monkeypatch.setattr("publisher.get_recent_posts", mock_get_recent_posts)

    # Need to mock get_wp_media_url as well
    async def mock_get_wp_media_url(id): return "http://img.com"
    monkeypatch.setattr("publisher.get_wp_media_url", mock_get_wp_media_url)

    url = await publish_article(
        title="Test Post",
        body="Test Body",
        category_id=1,
        image_path="dummy.jpg",
        tags=["tag1"],
        seo_desc="SEO"
    )

    assert url == "http://wp.com/new-post"
