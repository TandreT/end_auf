import sqlite3
import os
import difflib
import json
from datetime import datetime, timedelta
from typing import List, Dict, Any, Optional

def get_db_path(instance_name: Optional[str] = None):
    from config import BASE_DIR
    import os
    
    if instance_name is None:
        instance_name = os.environ.get("BOT_INSTANCE_NAME", "")
        
    if instance_name:
        root_dir = os.path.dirname(BASE_DIR)
        return os.path.join(root_dir, "instances", instance_name, "data", "state.db")
    return os.path.join(BASE_DIR, "state.db")

class ClosingConnection:
    def __init__(self, path):
        # Disable statement cache because it permanently locks DB on Windows
        self.conn = sqlite3.connect(path, timeout=5, cached_statements=0)
    def __getattr__(self, name):
        return getattr(self.conn, name)
    def __enter__(self):
        self.conn.__enter__()
        return self.conn
    def __exit__(self, exc_type, exc_val, exc_tb):
        try: self.conn.__exit__(exc_type, exc_val, exc_tb)
        except: pass
        self.conn.close()

class State:
    def __init__(self, instance_name: Optional[str] = None) -> None:
        self.instance_name = instance_name or os.environ.get("BOT_INSTANCE_NAME", "")
        self.db_path = get_db_path(self.instance_name)
        self._ensure_tables()

    def _get_conn(self):
        return ClosingConnection(self.db_path)

    def _ensure_tables(self):
        with self._get_conn() as conn:
            conn.execute("PRAGMA journal_mode=WAL") 
            cursor = conn.cursor()
            cursor.execute('''CREATE TABLE IF NOT EXISTS bot_state (key TEXT PRIMARY KEY, value TEXT)''')
            cursor.execute('''CREATE TABLE IF NOT EXISTS published_urls (url TEXT PRIMARY KEY, title TEXT, date TEXT)''')
            cursor.execute('''CREATE TABLE IF NOT EXISTS queue (
                id TEXT PRIMARY KEY, title TEXT, body TEXT, category_id INTEGER,
                topic_name TEXT, image_path TEXT, source_url TEXT, tags TEXT,
                seo_desc TEXT, ai_tool TEXT, status TEXT, published_url TEXT, added_at TEXT)''')
            cursor.execute('''CREATE TABLE IF NOT EXISTS analytics_daily (date TEXT PRIMARY KEY, count INTEGER DEFAULT 0)''')
            cursor.execute('''CREATE TABLE IF NOT EXISTS analytics_topics (topic TEXT PRIMARY KEY, count INTEGER DEFAULT 0)''')
            cursor.execute('''CREATE TABLE IF NOT EXISTS analytics_ai (tool TEXT PRIMARY KEY, count INTEGER DEFAULT 0)''')
            conn.commit()

    @staticmethod
    def shutdown_instance(instance_name: str):
        db_path = get_db_path(instance_name)
        if not os.path.exists(db_path): return
        
        try:
            # Force SQLite to merge journals and close files
            conn = sqlite3.connect(db_path, timeout=5, cached_statements=0)
            conn.execute("PRAGMA journal_mode=DELETE") 
            conn.close()
            import gc
            gc.collect()
        except: pass

    def _get_bot_state(self, key: str, default: Any = None) -> Any:
        with self._get_conn() as conn:
            cursor = conn.cursor()
            cursor.execute("SELECT value FROM bot_state WHERE key=?", (key,))
            row = cursor.fetchone()
            if row:
                return json.loads(row[0])
            return default

    def _set_bot_state(self, key: str, value: Any):
        with self._get_conn() as conn:
            cursor = conn.cursor()
            cursor.execute("INSERT OR REPLACE INTO bot_state (key, value) VALUES (?, ?)", (key, json.dumps(value)))
            conn.commit()

    def get_last_run(self) -> datetime:
        val = self._get_bot_state("last_run")
        if val:
            try: return datetime.fromisoformat(val)
            except: pass
        return datetime.now() - timedelta(days=1)

    def update_last_run(self):
        self._set_bot_state("last_run", datetime.now().isoformat())

    @property
    def data(self) -> Dict[str, Any]:
        with self._get_conn() as conn:
            cursor = conn.cursor()
            cursor.execute("SELECT key, value FROM bot_state")
            return {row[0]: json.loads(row[1]) for row in cursor.fetchall()}

    def get_next_topic(self) -> Optional[Dict[str, Any]]:
        from config import config
        topics = config.TOPICS
        if not topics: return None
        idx = (self._get_bot_state("last_topic_index", -1) + 1) % len(topics)
        self._set_bot_state("last_topic_index", idx)
        return topics[idx]

    def get_next_topic_batch(self, batch_size: int = 2) -> List[Dict[str, Any]]:
        """Return the next `batch_size` topics in rotation order."""
        from config import config
        topics = config.TOPICS
        if not topics: return []
        idx = self._get_bot_state("last_topic_index", -1)
        batch: List[Dict[str, Any]] = []
        for _ in range(batch_size):
            idx = (idx + 1) % len(topics)
            batch.append(topics[idx])
        self._set_bot_state("last_topic_index", idx)
        return batch

    def is_duplicate_topic(self, new_title: str, threshold: Optional[float] = None) -> bool:
        if threshold is None:
            try:
                from config import config
                threshold = config.SIMILARITY_THRESHOLD
            except: threshold = 0.7
        if not new_title: return False
        
        with self._get_conn() as conn:
            cursor = conn.cursor()
            cursor.execute("SELECT title FROM published_urls ORDER BY date DESC LIMIT 500")
            for row in cursor.fetchall():
                sim = difflib.SequenceMatcher(None, new_title.lower(), row[0].lower()).ratio()
                if sim > threshold: return True
        return False

    def add_to_queue(self, article_data: Dict[str, Any]) -> None:
        article_id = datetime.now().strftime("%Y%m%d%H%M%S%f")
        article_data["id"] = article_id
        article_data["added_at"] = datetime.now().isoformat()
        status = article_data.get("status", "scraped")
        
        with self._get_conn() as conn:
            cursor = conn.cursor()
            cursor.execute('''INSERT INTO queue 
            (id, title, body, category_id, topic_name, image_path, source_url, tags, seo_desc, ai_tool, status, published_url, added_at)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)''', (
                article_data.get("id"), article_data.get("title"), article_data.get("body"), 
                article_data.get("category_id"), article_data.get("topic_name"),
                article_data.get("image_path", ""), article_data.get("source_url"), 
                json.dumps(article_data.get("tags", [])), article_data.get("seo_desc", ""),
                article_data.get("ai_tool", ""), status, "", article_data.get("added_at")
            ))
            conn.commit()

    def update_queue_status(self, article_id: str, new_status: str) -> None:
        with self._get_conn() as conn:
            cursor = conn.cursor()
            cursor.execute("UPDATE queue SET status=? WHERE id=?", (new_status, str(article_id)))
            conn.commit()

    def update_queue_fields(self, article_id: str, updates: Dict[str, Any]) -> None:
        if not updates: return
        set_clause = ", ".join([f"{k}=?" for k in updates.keys()])
        values = list(updates.values())
        values.append(str(article_id))
        
        with self._get_conn() as conn:
            cursor = conn.cursor()
            cursor.execute(f"UPDATE queue SET {set_clause} WHERE id=?", tuple(values))
            conn.commit()

    def get_queue(self) -> List[Dict[str, Any]]:
        with self._get_conn() as conn:
            conn.row_factory = sqlite3.Row
            cursor = conn.cursor()
            cursor.execute("SELECT * FROM queue")
            results = []
            for row in cursor.fetchall():
                d = dict(row)
                if d.get("tags"):
                    d["tags"] = json.loads(d["tags"])
                results.append(d)
            return results

    def remove_from_queue(self, article_id) -> None:
        with self._get_conn() as conn:
            cursor = conn.cursor()
            if isinstance(article_id, list):
                placeholders = ','.join(['?'] * len(article_id))
                cursor.execute(f"DELETE FROM queue WHERE id IN ({placeholders})", tuple(str(x) for x in article_id))
            else:
                cursor.execute("DELETE FROM queue WHERE id=?", (str(article_id),))
            conn.commit()
            
    def clear_queue(self) -> None:
        with self._get_conn() as conn:
            cursor = conn.cursor()
            cursor.execute("DELETE FROM queue")
            conn.commit()

    def update_queue_item(self, article_id: str, title: str, body: str, seo_desc: str) -> None:
        with self._get_conn() as conn:
            cursor = conn.cursor()
            cursor.execute("UPDATE queue SET title=?, body=?, seo_desc=? WHERE id=?", (title, body, seo_desc, str(article_id)))
            conn.commit()

    def mark_as_published(self, article_id: str, url: str) -> None:
        with self._get_conn() as conn:
            cursor = conn.cursor()
            cursor.execute("UPDATE queue SET status='published', published_url=? WHERE id=?", (url, str(article_id)))
            conn.commit()

    def has_been_published(self, url: str) -> bool:
        with self._get_conn() as conn:
            cursor = conn.cursor()
            cursor.execute("SELECT 1 FROM published_urls WHERE url=?", (url,))
            return cursor.fetchone() is not None

    def record_publish(self, topic_name: Optional[str] = None, ai_tool: str = "chatgpt") -> None:
        current_count = self._get_bot_state("published_count", 0)
        self._set_bot_state("published_count", current_count + 1)
        self._set_bot_state("last_run", datetime.now().isoformat())
        
        today = datetime.now().strftime("%Y-%m-%d")
        with self._get_conn() as conn:
            cursor = conn.cursor()
            cursor.execute("SELECT count FROM analytics_daily WHERE date=?", (today,))
            row = cursor.fetchone()
            new_count = (row[0] + 1) if row else 1
            cursor.execute("INSERT OR REPLACE INTO analytics_daily (date, count) VALUES (?, ?)", (today, new_count))
            
            if topic_name:
                cursor.execute("SELECT count FROM analytics_topics WHERE topic=?", (topic_name,))
                row = cursor.fetchone()
                new_count = (row[0] + 1) if row else 1
                cursor.execute("INSERT OR REPLACE INTO analytics_topics (topic, count) VALUES (?, ?)", (topic_name, new_count))
                
            tool = ai_tool.lower()
            cursor.execute("SELECT count FROM analytics_ai WHERE tool=?", (tool,))
            row = cursor.fetchone()
            new_count = (row[0] + 1) if row else 1
            cursor.execute("INSERT OR REPLACE INTO analytics_ai (tool, count) VALUES (?, ?)", (tool, new_count))
            conn.commit()

    def record_published_url(self, url: str, title: str) -> None:
        date_str = datetime.now().isoformat()
        with self._get_conn() as conn:
            cursor = conn.cursor()
            cursor.execute("INSERT OR REPLACE INTO published_urls (url, title, date) VALUES (?, ?, ?)", (url, title, date_str))
            cursor.execute("SELECT COUNT(*) FROM published_urls")
            if cursor.fetchone()[0] > 500:
                cursor.execute("DELETE FROM published_urls WHERE url NOT IN (SELECT url FROM published_urls ORDER BY date DESC LIMIT 500)")
            conn.commit()

    def get_analytics(self) -> Dict[str, Any]:
        result = {"daily_stats": {}, "topic_performance": {}, "ai_usage": {}}
        with self._get_conn() as conn:
            cursor = conn.cursor()
            cursor.execute("SELECT date, count FROM analytics_daily")
            for row in cursor.fetchall(): result["daily_stats"][row[0]] = row[1]
            cursor.execute("SELECT topic, count FROM analytics_topics")
            for row in cursor.fetchall(): result["topic_performance"][row[0]] = row[1]
            cursor.execute("SELECT tool, count FROM analytics_ai")
            for row in cursor.fetchall(): result["ai_usage"][row[0]] = row[1]
        return result
