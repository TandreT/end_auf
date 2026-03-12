import pytest
import sqlite3
from config import Config
from database import get_db

@pytest.fixture
def mock_db_config(monkeypatch, tmp_path):
    db_path = tmp_path / "test_bot_data.db"
    monkeypatch.setattr("config.DB_PATH", str(db_path))
    monkeypatch.setattr("database.DB_PATH", str(db_path))

    # Ensure database is initialized before testing
    from database import init_db
    init_db()

    # Pre-populate some settings
    conn = sqlite3.connect(str(db_path))
    cursor = conn.cursor()
    cursor.execute("INSERT OR REPLACE INTO settings (key, value) VALUES ('wp_url', 'http://example.com')")
    cursor.execute("INSERT OR REPLACE INTO settings (key, value) VALUES ('wp_user', 'admin')")
    cursor.execute("INSERT OR REPLACE INTO settings (key, value) VALUES ('interval_min', '120')")
    cursor.execute("INSERT OR REPLACE INTO settings (key, value) VALUES ('auto_publish', '0')")
    cursor.execute("INSERT OR REPLACE INTO topics (name, is_active) VALUES ('Test Topic', 1)")
    cursor.execute("INSERT OR REPLACE INTO topics (name, is_active) VALUES ('Inactive Topic', 0)")
    conn.commit()
    conn.close()

    return db_path

def test_config_refresh(mock_db_config):
    config = Config()
    config.refresh()

    assert config.WORDPRESS_URL == "http://example.com"
    assert config.WP_USERNAME == "admin"
    assert config.RUN_INTERVAL_MINUTES == 120
    assert config.RUN_INTERVAL_HOURS == 2
    assert config.AUTO_PUBLISH is False

    assert len(config.TOPICS) >= 1
    # Check that Test Topic is in the active topics list
    active_topic_names = [t['name'] for t in config.TOPICS]
    assert "Test Topic" in active_topic_names
    assert "Inactive Topic" not in active_topic_names
