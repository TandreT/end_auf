import sqlite3
import os
import json
from datetime import datetime
from config import BASE_DIR

DB_PATH = os.path.join(BASE_DIR, "bot_data.db")

def get_db():
    conn = sqlite3.connect(DB_PATH)
    conn.execute("PRAGMA journal_mode=WAL") # Enable WAL mode
    conn.row_factory = sqlite3.Row
    return conn

def init_db():
    conn = get_db()
    cursor = conn.cursor()
    
    # Topics Table
    cursor.execute("""
    CREATE TABLE IF NOT EXISTS topics (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        name TEXT NOT NULL,
        source TEXT DEFAULT 'google', -- 'google', 'yahoo' or 'rss'
        url TEXT, -- Source URL for Yahoo or specific RSS
        google_topic TEXT, -- Section ID for Google News
        wp_category_id INTEGER,
        is_active INTEGER DEFAULT 1,
        last_processed_at TEXT
    )
    """)
    
    # Settings Table (Key-Value)
    cursor.execute("""
    CREATE TABLE IF NOT EXISTS settings (
        key TEXT PRIMARY KEY,
        value TEXT
    )
    """)
    
    # Articles/Queue Table
    cursor.execute("""
    CREATE TABLE IF NOT EXISTS articles (
        id TEXT PRIMARY KEY,
        title TEXT,
        body TEXT,
        category_id INTEGER,
        topic_name TEXT,
        image_path TEXT,
        inline_images TEXT, -- JSON string
        source_url TEXT,
        tags TEXT, -- JSON string
        seo_desc TEXT,
        ai_tool TEXT,
        status TEXT DEFAULT 'pending', -- 'pending', 'published', 'failed'
        added_at TEXT,
        published_at TEXT,
        published_url TEXT
    )
    """)
    
    # History Table (Duplicate Prevention)
    cursor.execute("""
    CREATE TABLE IF NOT EXISTS history (
        url TEXT PRIMARY KEY,
        title TEXT,
        published_at TEXT
    )
    """)
    
    conn.commit()

    # Pre-populate settings if they don't exist
    default_settings = {
        "wp_url": "",
        "wp_user": "",
        "wp_pass": "",
        "ai_tool": "chatgpt",
        "interval_min": "60",
        "auto_publish": "1",
        "sim_threshold": "0.7",
        "min_len": "600",
        "headless_mode": "0",
        "prompt_article": "Rewriten the following article professionally in English. Keep it engaging. Output format:\nTITLE: [Title here]\nBODY: [Body here]\nSEO_DESC: [SEO Description here]\nTAGS: [tag1, tag2]",
        "prompt_title": "Create a catchy headline for this article.",
        "prompt_seo": "Write a 150-character SEO description.",
        "prompt_fact_check": "Verify facts in the rewritten article against the original. If you find errors, fix them and provide the final corrected body."
    }
    
    for key, val in default_settings.items():
        cursor.execute("INSERT OR IGNORE INTO settings (key, value) VALUES (?, ?)", (key, val))

    # Insert default topics if table is empty
    cursor.execute("SELECT COUNT(*) FROM topics")
    if cursor.fetchone()[0] == 0:
        default_topics = [
            ("Economy", "yahoo", "https://finance.yahoo.com/news/rss", 1),
            ("Sport", "yahoo", "https://sports.yahoo.com/rss/", 1),
            ("Tech", "yahoo", "https://news.yahoo.com/rss/tech", 1),
            ("US Politics", "yahoo", "https://news.yahoo.com/rss/politics", 1),
            ("World", "yahoo", "https://news.yahoo.com/rss/world", 1)
        ]
        cursor.executemany("""
            INSERT INTO topics (name, source, url, wp_category_id) 
            VALUES (?, ?, ?, ?)
        """, default_topics)
    
    conn.commit()
    conn.close()

# Helper functions for Settings
def save_setting(key, value):
    conn = get_db()
    conn.execute("INSERT OR REPLACE INTO settings (key, value) VALUES (?, ?)", (key, str(value)))
    conn.commit()
    conn.close()

def get_setting(key, default=None):
    conn = get_db()
    res = conn.execute("SELECT value FROM settings WHERE key = ?", (key,)).fetchone()
    conn.close()
    return res[0] if res else default

# Initialize on import
init_db()
