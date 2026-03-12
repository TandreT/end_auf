import pytest
from unittest.mock import patch, MagicMock
from scraper import fetch_yahoo_rss, get_article_candidates
import httpx

@pytest.mark.asyncio
async def test_fetch_yahoo_rss(monkeypatch):
    class MockResponse:
        def __init__(self, content):
            self.content = content
        def raise_for_status(self): pass

    class MockClient:
        async def __aenter__(self): return self
        async def __aexit__(self, exc_type, exc, tb): pass
        async def get(self, *args, **kwargs):
            xml_data = """<?xml version="1.0" encoding="UTF-8"?>
            <rss version="2.0">
                <channel>
                    <item>
                        <title>Yahoo Article 1</title>
                        <link>http://yahoo.com/1</link>
                    </item>
                    <item>
                        <title>Yahoo Article 2</title>
                        <link>http://yahoo.com/2</link>
                    </item>
                </channel>
            </rss>
            """
            return MockResponse(xml_data)

    monkeypatch.setattr("httpx.AsyncClient", MockClient)

    class MockState:
        def has_been_published(self, url): return False

    candidates = await fetch_yahoo_rss("http://yahoo.com/rss", MockState())
    assert len(candidates) == 2
    assert candidates[0]["title"] == "Yahoo Article 1"
    assert candidates[0]["url"] == "http://yahoo.com/1"

@pytest.mark.asyncio
async def test_get_article_candidates_yahoo(monkeypatch):
    async def mock_fetch_yahoo_rss(url, state):
        return [{"title": "Yahoo 1", "url": "http://yahoo/1"}]

    monkeypatch.setattr("scraper.fetch_yahoo_rss", mock_fetch_yahoo_rss)

    topic = {"source": "yahoo", "url": "http://yahoo.com/rss"}
    candidates = await get_article_candidates(topic, None)

    assert len(candidates) == 1
    assert candidates[0]["title"] == "Yahoo 1"

@pytest.mark.asyncio
async def test_get_article_candidates_google(monkeypatch):
    class MockResponse:
        def __init__(self, text):
            self.text = text
        def raise_for_status(self): pass

    class MockClient:
        async def __aenter__(self): return self
        async def __aexit__(self, exc_type, exc, tb): pass
        async def get(self, *args, **kwargs):
            xml_data = """<?xml version="1.0" encoding="UTF-8"?>
            <rss version="2.0">
                <channel>
                    <item>
                        <title>Google Article 1</title>
                        <link>http://news.google.com/1</link>
                    </item>
                </channel>
            </rss>
            """
            return MockResponse(xml_data)

    monkeypatch.setattr("httpx.AsyncClient", MockClient)

    def mock_decoder(url):
        return url

    monkeypatch.setattr("scraper.new_decoderv1", mock_decoder)

    class MockState:
        def has_been_published(self, url): return False

    topic = {"source": "google", "google_topic": "WORLD"}
    candidates = await get_article_candidates(topic, MockState())

    assert len(candidates) == 1
    assert candidates[0]["title"] == "Google Article 1"
    assert candidates[0]["url"] == "http://news.google.com/1"
