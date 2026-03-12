import pytest
import sqlite3
import json
import os

@pytest.fixture
def mock_state(monkeypatch, tmp_path):
    db_path = tmp_path / "test_state.db"

    monkeypatch.setattr("database.DB_PATH", str(db_path))
    monkeypatch.setattr("state.DB_PATH", str(db_path))
    monkeypatch.setattr("config.DB_PATH", str(db_path))

    # Initialize DB
    from database import init_db
    init_db()

    # Pre-populate topics
    conn = sqlite3.connect(str(db_path))
    conn.execute("INSERT INTO topics (name, is_active) VALUES ('Topic1', 1)")
    conn.execute("INSERT INTO topics (name, is_active) VALUES ('Topic2', 1)")
    conn.commit()
    conn.close()

    from state import State
    return State()

def test_has_been_published(mock_state):
    conn = sqlite3.connect(str(mock_state.DB_PATH))
    conn.execute("INSERT INTO history (url, title) VALUES ('http://test.com', 'Test')")
    conn.commit()
    conn.close()

    assert mock_state.has_been_published('http://test.com') is True
    assert mock_state.has_been_published('http://new.com') is False

def test_record_published_url(mock_state):
    mock_state.record_published_url('http://record.com', 'Recorded')
    assert mock_state.has_been_published('http://record.com') is True

def test_add_get_queue(mock_state):
    article_data = {
        "title": "Test Article",
        "body": "Test Body",
        "category_id": 1,
        "topic_name": "Topic1",
        "image_path": "/path/to/img",
        "inline_images": ["img1", "img2"],
        "source_url": "http://source.com",
        "tags": ["tag1", "tag2"],
        "seo_desc": "SEO description",
        "ai_tool": "chatgpt",
        "status": "pending"
    }

    mock_state.add_to_queue(article_data)

    queue = mock_state.get_queue()
    assert len(queue) == 1
    assert queue[0]["title"] == "Test Article"
    assert queue[0]["status"] == "pending"

def test_mark_as_published(mock_state):
    article_data = {
        "title": "Publish Me",
        "status": "pending"
    }
    mock_state.add_to_queue(article_data)
    queue = mock_state.get_queue()
    article_id = queue[0]["id"]

    mock_state.mark_as_published(article_id, "http://published.com")

    queue_after = mock_state.get_queue()
    assert len(queue_after) == 0  # Should be empty since it only fetches 'pending' or 'failed' by default

    # Check if status updated in DB
    conn = sqlite3.connect(str(mock_state.DB_PATH))
    conn.row_factory = sqlite3.Row
    res = conn.execute("SELECT status FROM articles WHERE id = ?", (article_id,)).fetchone()
    conn.close()

    assert res['status'] == 'published'
