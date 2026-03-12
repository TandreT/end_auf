import pytest
import sqlite3
import os
from database import get_db, init_db, save_setting, get_setting

@pytest.fixture
def temp_db(monkeypatch, tmp_path):
    db_path = tmp_path / "test_db.sqlite"

    # Mock database functions instead of monkeypatching the module constant
    def mock_get_db():
        conn = sqlite3.connect(str(db_path))
        conn.row_factory = sqlite3.Row
        return conn

    monkeypatch.setattr("database.DB_PATH", str(db_path))
    monkeypatch.setattr("database.get_db", mock_get_db)
    init_db()
    return db_path

def test_init_db(temp_db):
    conn = sqlite3.connect(str(temp_db))
    cursor = conn.cursor()

    cursor.execute("SELECT name FROM sqlite_master WHERE type='table'")
    tables = [row[0] for row in cursor.fetchall()]

    assert "topics" in tables
    assert "settings" in tables
    assert "articles" in tables
    assert "history" in tables

def test_save_get_setting(temp_db):
    save_setting("test_key", "test_value")
    val = get_setting("test_key")
    assert val == "test_value"

    # Update existing setting
    save_setting("test_key", "new_value")
    val = get_setting("test_key")
    assert val == "new_value"

    # Default value
    val = get_setting("nonexistent_key", "default")
    assert val == "default"
