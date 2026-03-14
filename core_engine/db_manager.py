import sqlite3
import os
import json
from datetime import datetime
from typing import List, Dict, Any, Optional

class WorkspaceDB:
    def __init__(self, workspace_name: str, root_dir: str = "."):
        self.workspace_name = workspace_name
        self.workspace_path = os.path.join(root_dir, "workspaces", workspace_name)
        self.db_path = os.path.join(self.workspace_path, "data", "state.db")
        
        # Ensure directories exist
        os.makedirs(os.path.dirname(self.db_path), exist_ok=True)
        os.makedirs(os.path.join(self.workspace_path, "logs"), exist_ok=True)
        
        self._initialize_db()

    def _get_connection(self):
        conn = sqlite3.connect(self.db_path, timeout=30)
        conn.row_factory = sqlite3.Row
        conn.execute("PRAGMA journal_mode=WAL;")
        conn.execute("PRAGMA synchronous=NORMAL;")
        return conn

    def _initialize_db(self):
        with self._get_connection() as conn:
            # 1. Fingerprints table
            conn.execute("""
                CREATE TABLE IF NOT EXISTS fingerprints (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    user_agent TEXT,
                    proxy TEXT,
                    screen_res TEXT,
                    timezone TEXT,
                    location TEXT,
                    language TEXT,
                    canvas_seed INTEGER,
                    webgl_vendor TEXT,
                    webgl_renderer TEXT,
                    audio_delta REAL,
                    webrtc_mode TEXT DEFAULT 'block',
                    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
                )
            """)
            
            # 2. Prompts table
            conn.execute("""
                CREATE TABLE IF NOT EXISTS prompts (
                    key TEXT PRIMARY KEY,
                    value TEXT
                )
            """)
            
            # 3. Articles Queue
            conn.execute("""
                CREATE TABLE IF NOT EXISTS queue (
                    id TEXT PRIMARY KEY,
                    title TEXT,
                    body TEXT,
                    source_url TEXT,
                    topic_name TEXT,
                    category_id INTEGER,
                    image_path TEXT,
                    tags TEXT,
                    seo_desc TEXT,
                    ai_tool TEXT,
                    status TEXT DEFAULT 'scraped',
                    published_url TEXT,
                    added_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                    last_updated TIMESTAMP DEFAULT CURRENT_TIMESTAMP
                )
            """)
            
            # 4. Logs table
            conn.execute("""
                CREATE TABLE IF NOT EXISTS logs (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    level TEXT,
                    step TEXT,
                    message TEXT,
                    timestamp TIMESTAMP DEFAULT CURRENT_TIMESTAMP
                )
            """)
            
            # 5. Publishing History (for duplicate detection)
            conn.execute("""
                CREATE TABLE IF NOT EXISTS published_history (
                    url_hash TEXT PRIMARY KEY,
                    title TEXT,
                    published_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
                )
            """)
            conn.commit()

    # --- LOGGING ---
    def add_log(self, level: str, step: str, message: str):
        with self._get_connection() as conn:
            conn.execute("INSERT INTO logs (level, step, message) VALUES (?, ?, ?)", 
                         (level, step, message))
            conn.commit()

    # --- PROMPTS ---
    def set_prompt(self, key: str, value: str):
        with self._get_connection() as conn:
            conn.execute("INSERT OR REPLACE INTO prompts (key, value) VALUES (?, ?)", (key, value))
            conn.commit()

    def get_prompt(self, key: str, default: str = "") -> str:
        with self._get_connection() as conn:
            row = conn.execute("SELECT value FROM prompts WHERE key=?", (key,)).fetchone()
            return row['value'] if row else default

    # --- FINGERPRINTS ---
    def save_fingerprint(self, data: Dict[str, Any]):
        with self._get_connection() as conn:
            keys = ', '.join(data.keys())
            placeholders = ', '.join(['?'] * len(data))
            conn.execute(f"INSERT INTO fingerprints ({keys}) VALUES ({placeholders})", 
                         tuple(data.values()))
            conn.commit()

    def get_fingerprint(self) -> Optional[Dict[str, Any]]:
        with self._get_connection() as conn:
            row = conn.execute("SELECT * FROM fingerprints ORDER BY id DESC LIMIT 1").fetchone()
            return dict(row) if row else None

    # --- QUEUE MANAGEMENT ---
    def add_to_queue(self, article: Dict[str, Any]):
        with self._get_connection() as conn:
            conn.execute("""
                INSERT INTO queue (id, title, body, source_url, topic_name, category_id, tags)
                VALUES (?, ?, ?, ?, ?, ?, ?)
            """, (
                article['id'], article['title'], article['body'], article['source_url'],
                article['topic_name'], article['category_id'], json.dumps(article.get('tags', []))
            ))
            conn.commit()

    def update_article(self, article_id: str, updates: Dict[str, Any]):
        set_clause = ", ".join([f"{k}=?" for k in updates.keys()])
        values = list(updates.values())
        values.append(article_id)
        with self._get_connection() as conn:
            conn.execute(f"UPDATE queue SET {set_clause}, last_updated=CURRENT_TIMESTAMP WHERE id=?", 
                         tuple(values))
            conn.commit()

    def get_pending_tasks(self, status: str) -> List[Dict[str, Any]]:
        with self._get_connection() as conn:
            rows = conn.execute("SELECT * FROM queue WHERE status=? ORDER BY added_at ASC", (status,)).fetchall()
            return [dict(r) for r in rows]
