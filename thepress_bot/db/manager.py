import os
import sqlite3
import json
from datetime import datetime
from typing import Any, Optional, List, Dict
from paths import DB_FILE
from utils import log

class DatabaseManager:
    """Enterprise-grade SQLite Data Access Layer for ThePressBot."""
    
    def __init__(self):
        self.conn = sqlite3.connect(DB_FILE, check_same_thread=False)
        self.conn.row_factory = sqlite3.Row
        self._init_db()

    def _init_db(self):
        with self.conn:
            # Tables creation (Core Logic Preserved)
            self.conn.executescript("""
                CREATE TABLE IF NOT EXISTS settings (key TEXT PRIMARY KEY, value TEXT);
                CREATE TABLE IF NOT EXISTS topics (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    name TEXT UNIQUE,
                    wp_category_id INTEGER,
                    google_topic TEXT,
                    rss_url TEXT,
                    is_active INTEGER DEFAULT 1
                );
                CREATE TABLE IF NOT EXISTS article_queue (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    title TEXT,
                    body TEXT,
                    category_id INTEGER,
                    topic_name TEXT,
                    image_path TEXT,
                    source_url TEXT,
                    tags TEXT,
                    seo_desc TEXT,
                    ai_tool TEXT,
                    status TEXT DEFAULT 'pending', -- pending, processing, published, failed
                    error_log TEXT,
                    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                    published_url TEXT
                );
                CREATE TABLE IF NOT EXISTS published_history (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    url TEXT UNIQUE,
                    title TEXT,
                    published_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
                );
                CREATE TABLE IF NOT EXISTS topic_rotation (
                    topic_name TEXT PRIMARY KEY,
                    last_processed TIMESTAMP DEFAULT '2000-01-01 00:00:00'
                );
                CREATE TABLE IF NOT EXISTS system_meta (key TEXT PRIMARY KEY, value TEXT);
            """)

    def get_setting(self, key: str, default: Any = None) -> Any:
        cursor = self.conn.cursor()
        cursor.execute("SELECT value FROM settings WHERE key = ?", (key,))
        row = cursor.fetchone()
        if row:
            try:
                return json.loads(row["value"])
            except:
                return row["value"]
        return default

    def set_setting(self, key: str, value: Any):
        val_str = json.dumps(value) if not isinstance(value, (str, int, float, bool)) else str(value)
        with self.conn:
            self.conn.execute("INSERT OR REPLACE INTO settings (key, value) VALUES (?, ?)", (key, val_str))

    def add_to_queue(self, data: Dict[str, Any]):
        """Safe article addition with status management."""
        try:
            with self.conn:
                self.conn.execute("""
                    INSERT INTO article_queue 
                    (title, body, category_id, topic_name, image_path, source_url, tags, seo_desc, ai_tool, status)
                    VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """, (
                    data["title"], data["body"], data["category_id"], data["topic_name"],
                    data.get("image_path"), data["source_url"], json.dumps(data.get("tags", [])),
                    data.get("seo_desc", ""), data.get("ai_tool", ""), data.get("status", "pending")
                ))
        except Exception as e:
            log.error(f"DB Error (Queue Add): {e}")

    def update_article_status(self, article_id: int, status: str, error_log: str = None, pub_url: str = None):
        with self.conn:
            self.conn.execute(
                "UPDATE article_queue SET status = ?, error_log = ?, published_url = ? WHERE id = ?",
                (status, error_log, pub_url, article_id)
            )

    def get_queue(self, status: str = None) -> List[Dict]:
        cursor = self.conn.cursor()
        if status:
            cursor.execute("SELECT * FROM article_queue WHERE status = ? ORDER BY created_at ASC", (status,))
        else:
            cursor.execute("SELECT * FROM article_queue ORDER BY created_at ASC")
        return [dict(row) for row in cursor.fetchall()]

    def get_stats(self) -> Dict[str, int]:
        cursor = self.conn.cursor()
        cursor.execute("SELECT status, COUNT(*) as count FROM article_queue GROUP BY status")
        stats = {row["status"]: row["count"] for row in cursor.fetchall()}
        
        cursor.execute("SELECT COUNT(*) FROM published_history")
        stats["total_published"] = cursor.fetchone()[0]
        return stats

    def close(self):
        self.conn.close()

# Singleton for ease of use across modules
db = DatabaseManager()
