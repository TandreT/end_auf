import os
import sqlite3
import json
from datetime import datetime
from typing import Any, Optional, List, Dict
from paths import DB_FILE
from utils import log

class State:
    def __init__(self):
        self.conn = sqlite3.connect(DB_FILE, check_same_thread=False)
        self.conn.row_factory = sqlite3.Row
        self._init_db()

    def _init_db(self):
        with self.conn:
            # Table for settings
            self.conn.execute("""
                CREATE TABLE IF NOT EXISTS settings (
                    key TEXT PRIMARY KEY,
                    value TEXT
                )
            """)
            # Table for topics
            self.conn.execute("""
                CREATE TABLE IF NOT EXISTS topics (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    name TEXT UNIQUE,
                    wp_category_id INTEGER,
                    google_topic TEXT,
                    rss_url TEXT,
                    is_active INTEGER DEFAULT 1
                )
            """)
            # Table for browser sessions
            self.conn.execute("""
                CREATE TABLE IF NOT EXISTS sessions (
                    session_id TEXT PRIMARY KEY,
                    data TEXT,
                    updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
                )
            """)
            # Table for published history
            self.conn.execute("""
                CREATE TABLE IF NOT EXISTS published_history (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    url TEXT UNIQUE,
                    title TEXT,
                    published_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
                )
            """)
            # Table for the article queue
            self.conn.execute("""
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
                    status TEXT DEFAULT 'pending',
                    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                    published_url TEXT
                )
            """)
            # Table for topic rotation tracking
            self.conn.execute("""
                CREATE TABLE IF NOT EXISTS topic_rotation (
                    topic_name TEXT PRIMARY KEY,
                    last_processed TIMESTAMP DEFAULT '2000-01-01 00:00:00'
                )
            """)
            # Table for global system metadata
            self.conn.execute("""
                CREATE TABLE IF NOT EXISTS system_meta (
                    key TEXT PRIMARY KEY,
                    value TEXT
                )
            """)

    def get_setting(self, key: str, default: Any = None) -> Any:
        try:
            cursor = self.conn.cursor()
            cursor.execute("SELECT value FROM settings WHERE key = ?", (key,))
            row = cursor.fetchone()
            if row:
                try:
                    return json.loads(row["value"])
                except:
                    return row["value"]
        except Exception as e:
            log.error(f"Error getting setting {key}: {e}")
        return default

    def set_setting(self, key: str, value: Any):
        try:
            val_str = json.dumps(value) if not isinstance(value, str) else value
            with self.conn:
                self.conn.execute(
                    "INSERT OR REPLACE INTO settings (key, value) VALUES (?, ?)",
                    (key, val_str)
                )
        except Exception as e:
            log.error(f"Error setting {key}: {e}")

    def get_all_topics(self) -> List[Dict]:
        try:
            cursor = self.conn.cursor()
            cursor.execute("SELECT * FROM topics WHERE is_active = 1")
            return [dict(row) for row in cursor.fetchall()]
        except Exception as e:
            log.error(f"Error getting topics: {e}")
            return []

    def add_topic(self, topic_data: dict):
        try:
            with self.conn:
                self.conn.execute(
                    """INSERT OR REPLACE INTO topics (name, wp_category_id, google_topic, rss_url) 
                       VALUES (?, ?, ?, ?)""",
                    (topic_data["name"], topic_data["wp_category_id"], 
                     topic_data["google_topic"], topic_data["rss_url"])
                )
        except Exception as e:
            log.error(f"Error adding topic: {e}")

    def has_been_published(self, url: str) -> bool:
        cursor = self.conn.cursor()
        cursor.execute("SELECT 1 FROM published_history WHERE url = ?", (url,))
        return cursor.fetchone() is not None

    def is_duplicate_topic(self, title: str) -> bool:
        """Advanced duplicate check: checks exact title and keyword intersection."""
        if not title:
            return False
            
        cursor = self.conn.cursor()
        
        # 1. Exact match check
        cursor.execute("SELECT 1 FROM article_queue WHERE title = ?", (title,))
        if cursor.fetchone(): return True
        cursor.execute("SELECT 1 FROM published_history WHERE title = ?", (title,))
        if cursor.fetchone(): return True
            
        # 2. Keyword Intersection Check (Semantic similarity)
        import re
        words = set(re.findall(r'\w{4,}', title.lower()))
        if not words: return False
        
        cursor.execute("SELECT title FROM article_queue ORDER BY created_at DESC LIMIT 50")
        recent_titles = [row["title"] for row in cursor.fetchall()]
        cursor.execute("SELECT title FROM published_history ORDER BY published_at DESC LIMIT 50")
        recent_titles += [row["title"] for row in cursor.fetchall()]
        
        for recent_title in recent_titles:
            recent_words = set(re.findall(r'\w{4,}', recent_title.lower()))
            if not recent_words: continue
            
            common = words.intersection(recent_words)
            if not common: continue
            
            overlap = len(common) / max(len(words), len(recent_words))
            if overlap > 0.6: 
                log.info(f"Semantic duplicate detected! '{title}' matches '{recent_title}' ({int(overlap*100)}%)")
                return True

        return False

    def record_published_url(self, url: str, title: str):
        try:
            with self.conn:
                self.conn.execute(
                    "INSERT OR IGNORE INTO published_history (url, title) VALUES (?, ?)",
                    (url, title),
                )
        except Exception as e:
            log.error(f"DB Error recording URL: {e}")

    def add_to_queue(self, article_data: dict):
        try:
            with self.conn:
                self.conn.execute(
                    """
                    INSERT INTO article_queue 
                    (title, body, category_id, topic_name, image_path, source_url, tags, seo_desc, ai_tool, status)
                    VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                    (
                        article_data["title"],
                        article_data["body"],
                        article_data["category_id"],
                        article_data["topic_name"],
                        article_data["image_path"],
                        article_data["source_url"],
                        json.dumps(article_data.get("tags", [])),
                        article_data.get("seo_desc", ""),
                        article_data.get("ai_tool", ""),
                        article_data.get("status", "pending"),
                    ),
                )
        except Exception as e:
            log.error(f"DB Error adding to queue: {e}")

    def get_queue(self) -> list:
        cursor = self.conn.cursor()
        cursor.execute("SELECT * FROM article_queue ORDER BY created_at ASC")
        rows = cursor.fetchall()
        result = []
        for row in rows:
            d = dict(row)
            d["tags"] = json.loads(d["tags"]) if d["tags"] else []
            result.append(d)
        return result

    def mark_as_published(self, article_id: int, url: str):
        try:
            with self.conn:
                self.conn.execute(
                    "UPDATE article_queue SET status = 'published', published_url = ? WHERE id = ?",
                    (url, article_id),
                )
        except Exception as e:
            log.error(f"DB Error marking as published: {e}")

    def remove_from_queue(self, article_id):
        try:
            with self.conn:
                self.conn.execute(
                    "DELETE FROM article_queue WHERE id = ?", (article_id,)
                )
        except Exception as e:
            log.error(f"DB Error removing from queue: {e}")

    def remove_multiple_from_queue(self, ids: list):
        try:
            with self.conn:
                placeholders = ",".join(["?"] * len(ids))
                self.conn.execute(
                    f"DELETE FROM article_queue WHERE id IN ({placeholders})", ids
                )
        except Exception as e:
            log.error(f"DB Error removing multiple from queue: {e}")

    def clear_queue(self):
        try:
            with self.conn:
                self.conn.execute(
                    "DELETE FROM article_queue WHERE status != 'published'"
                )
        except Exception as e:
            log.error(f"DB Error clearing queue: {e}")

    def record_last_run(self):
        try:
            now = datetime.now().isoformat()
            with self.conn:
                self.conn.execute(
                    "INSERT OR REPLACE INTO system_meta (key, value) VALUES ('last_run', ?)",
                    (now,)
                )
        except Exception as e:
            log.error(f"DB Error recording last run: {e}")

    @property
    def data(self):
        last_run = None
        try:
            cursor = self.conn.cursor()
            cursor.execute("SELECT value FROM system_meta WHERE key = 'last_run'")
            row = cursor.fetchone()
            if row:
                last_run = row["value"]
        except Exception:
            pass
            
        return {
            "last_run": last_run,
            "analytics": {"total_published": self._get_total_published()}
        }

    def _get_total_published(self):
        cursor = self.conn.cursor()
        cursor.execute("SELECT COUNT(*) FROM published_history")
        row = cursor.fetchone()
        return row[0] if row else 0

    def get_next_topic_batch(self, batch_size: int = 1) -> list:
        active_topics = self.get_all_topics()
        if not active_topics:
            return []

        with self.conn:
            for t in active_topics:
                self.conn.execute(
                    "INSERT OR IGNORE INTO topic_rotation (topic_name) VALUES (?)",
                    (t["name"],),
                )

        cursor = self.conn.cursor()
        topic_names = [t["name"] for t in active_topics]
        placeholders = ",".join(["?"] * len(topic_names))

        query = f"SELECT topic_name FROM topic_rotation WHERE topic_name IN ({placeholders}) ORDER BY last_processed ASC LIMIT ?"
        cursor.execute(query, topic_names + [batch_size])

        selected_names = [row["topic_name"] for row in cursor.fetchall()]

        now = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
        with self.conn:
            for name in selected_names:
                self.conn.execute(
                    "UPDATE topic_rotation SET last_processed = ? WHERE topic_name = ?",
                    (now, name),
                )

        return [t for t in active_topics if t["name"] in selected_names]

    def set_session(self, session_id: str, data: Any):
        try:
            val_str = json.dumps(data) if not isinstance(data, str) else data
            with self.conn:
                self.conn.execute(
                    "INSERT OR REPLACE INTO sessions (session_id, data, updated_at) VALUES (?, ?, CURRENT_TIMESTAMP)",
                    (session_id, val_str)
                )
        except Exception as e:
            log.error(f"Error setting session {session_id}: {e}")

    def get_session(self, session_id: str) -> Optional[Dict]:
        try:
            cursor = self.conn.cursor()
            cursor.execute("SELECT data FROM sessions WHERE session_id = ?", (session_id,))
            row = cursor.fetchone()
            if row:
                return json.loads(row["data"])
        except Exception as e:
            log.error(f"Error getting session {session_id}: {e}")
        return None

    def close(self):
        self.conn.close()
