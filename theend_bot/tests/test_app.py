import pytest
from flask import json
import sys
import os

# Add bot root to path
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

@pytest.fixture
def client(monkeypatch, tmp_path):
    # Setup test DB
    db_path = tmp_path / "test_app.db"
    monkeypatch.setattr("app.BASE_DIR", str(tmp_path))
    monkeypatch.setattr("config.DB_PATH", str(db_path))
    monkeypatch.setattr("database.DB_PATH", str(db_path))
    monkeypatch.setattr("state.DB_PATH", str(db_path))

    import database
    database.init_db()

    from app import app
    app.config['TESTING'] = True
    with app.test_client() as client:
        yield client

def test_api_settings_get(client):
    response = client.get('/api/settings')
    assert response.status_code == 200
    data = json.loads(response.data)
    assert 'wordpress' in data
    assert 'ai' in data
    assert 'bot' in data

def test_api_settings_post(client):
    test_settings = {
        "wordpress": {"url": "http://test.com", "username": "admin", "app_password": "pass"},
        "ai": {"tool": "gemini"},
        "bot": {"run_interval_hours": 2, "run_interval_minutes": 30, "headless_mode": True, "auto_publish": False},
        "advanced": {"similarity_threshold": 0.8, "min_article_len": 500},
        "topics": [{"name": "Test", "is_active": True}]
    }

    response = client.post('/api/settings', json=test_settings)
    assert response.status_code == 200

    # Verify via GET
    get_response = client.get('/api/settings')
    data = json.loads(get_response.data)
    assert data["wordpress"]["url"] == "http://test.com"
    assert data["ai"]["tool"] == "gemini"
    assert data["bot"]["run_interval_minutes"] == 150 # 2 * 60 + 30

def test_api_bot_status(client):
    response = client.get('/api/bot/status')
    assert response.status_code == 200
    data = json.loads(response.data)
    assert 'running' in data

def test_api_queue_get(client):
    response = client.get('/api/queue')
    assert response.status_code == 200
    data = json.loads(response.data)
    assert isinstance(data, list)

def test_api_analytics(client):
    response = client.get('/api/analytics')
    assert response.status_code == 200
    data = json.loads(response.data)
    assert 'published_count' in data
    assert 'pending_count' in data
