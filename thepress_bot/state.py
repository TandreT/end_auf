import os
import sqlite3
import json
from datetime import datetime
from config import BASE_DIR, config
from utils import log

DB_FILE = os.path.join(BASE_DIR, "bot_database.db")

class State:
    def __init__(self):
        self.conn = sqlite3.connect(DB_FILE, check_same_thread=False)
        self.conn.row_factory = sqlite3.Row
        self._init_db()

    def _init_db(self):
        with self.conn:
            # Table for published history (to avoid duplicates)
            self.conn.execute('''
                CREATE TABLE IF NOT EXISTS published_history (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    url TEXT UNIQUE,
                    title TEXT,
                    published_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
                )
            ''')
            # Table for the article queue
            self.conn.execute('''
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
                    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
                )
            ''')
            # Table for topic rotation tracking
            self.conn.execute('''
                CREATE TABLE IF NOT EXISTS topic_rotation (
                    topic_name TEXT PRIMARY KEY,
                    last_processed TIMESTAMP DEFAULT '2000-01-01 00:00:00'
                )
            ''')

    def has_been_published(self, url: str) -> bool:
        cursor = self.conn.cursor()
        cursor.execute("SELECT 1 FROM published_history WHERE url = ?", (url,))
        return cursor.fetchone() is not None

    def is_duplicate_topic(self, title: str) -> bool:
        """Simple check to see if an article with a very similar title was already queued/published."""
        cursor = self.conn.cursor()
        # A simple EXACT match for now, could be enhanced with fuzzy matching
        cursor.execute("SELECT 1 FROM article_queue WHERE title = ?", (title,))
        if cursor.fetchone(): return True
        
        cursor.execute("SELECT 1 FROM published_history WHERE title = ?", (title,))
        return cursor.fetchone() is not None

    def record_published_url(self, url: str, title: str):
        try:
            with self.conn:
                self.conn.execute("INSERT OR IGNORE INTO published_history (url, title) VALUES (?, ?)", (url, title))
        except Exception as e:
            log.error(f"DB Error recording URL: {e}")

    def add_to_queue(self, article_data: dict):
        try:
            with self.conn:
                self.conn.execute('''
                    INSERT INTO article_queue 
                    (title, body, category_id, topic_name, image_path, source_url, tags, seo_desc, ai_tool, status)
                    VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                ''', (
                    article_data['title'],
                    article_data['body'],
                    article_data['category_id'],
                    article_data['topic_name'],
                    article_data['image_path'],
                    article_data['source_url'],
                    json.dumps(article_data.get('tags', [])),
                    article_data.get('seo_desc', ''),
                    article_data.get('ai_tool', ''),
                    article_data.get('status', 'pending')
                ))
        except Exception as e:
            log.error(f"DB Error adding to queue: {e}")

    def get_queue(self) -> list:
        cursor = self.conn.cursor()
        cursor.execute("SELECT * FROM article_queue ORDER BY created_at ASC")
        rows = cursor.fetchall()
        result = []
        for row in rows:
            d = dict(row)
            d['tags'] = json.loads(d['tags']) if d['tags'] else []
            result.append(d)
        return result

    def mark_as_published(self, article_id: int, url: str):
        try:
            with self.conn:
                self.conn.execute("UPDATE article_queue SET status = 'published' WHERE id = ?", (article_id,))
        except Exception as e:
            log.error(f"DB Error marking as published: {e}")

    def remove_from_queue(self, article_id):
        try:
            with self.conn:
                self.conn.execute("DELETE FROM article_queue WHERE id = ?", (article_id,))
        except Exception as e:
            log.error(f"DB Error removing from queue: {e}")

    def remove_multiple_from_queue(self, ids: list):
        try:
            with self.conn:
                placeholders = ','.join(['?'] * len(ids))
                self.conn.execute(f"DELETE FROM article_queue WHERE id IN ({placeholders})", ids)
        except Exception as e:
            log.error(f"DB Error removing multiple from queue: {e}")

    def clear_queue(self):
        try:
            with self.conn:
                self.conn.execute("DELETE FROM article_queue WHERE status != 'published'")
        except Exception as e:
            log.error(f"DB Error clearing queue: {e}")

    def record_publish(self, topic_name: str, ai_tool: str):
        pass

    @property
    def data(self):
        # Mock data property for legacy app.py compatibility
        return {"analytics": {"total_published": self._get_total_published()}}

    def _get_total_published(self):
        cursor = self.conn.cursor()
        cursor.execute("SELECT COUNT(*) FROM published_history")
        row = cursor.fetchone()
        return row[0] if row else 0

    def get_next_topic_batch(self, batch_size: int = 1) -> list:
        """Returns the topics that haven't been processed in the longest time."""
        active_topics = config.TOPICS
        if not active_topics: return []

        # Ensure all active topics are in the rotation table
        with self.conn:
            for t in active_topics:
                self.conn.execute("INSERT OR IGNORE INTO topic_rotation (topic_name) VALUES (?)", (t['name'],))

        cursor = self.conn.cursor()
        topic_names = [t['name'] for t in active_topics]
        placeholders = ','.join(['?'] * len(topic_names))
        
        query = f"SELECT topic_name FROM topic_rotation WHERE topic_name IN ({placeholders}) ORDER BY last_processed ASC LIMIT ?"
        cursor.execute(query, topic_names + [batch_size])
        
        selected_names = [row['topic_name'] for row in cursor.fetchall()]
        
        # Update last_processed for selected topics
        now = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
        with self.conn:
            for name in selected_names:
                self.conn.execute("UPDATE topic_rotation SET last_processed = ? WHERE topic_name = ?", (now, name))
                
        # Return the actual topic objects from config
        return [t for t in active_topics if t['name'] in selected_names]

    def close(self):
        self.conn.close()
