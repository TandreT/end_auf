import sqlite3
import os
import difflib
import json
from datetime import datetime
from typing import List, Dict, Any, Optional
from database import get_db, init_db

class State:
    def __init__(self) -> None:
        init_db() # Ensure DB exists

    def get_next_topic_batch(self, batch_size: int = 2) -> List[Dict[str, Any]]:
        """Get the next set of topics to process based on 'last_processed_at'."""
        conn = get_db()
        # Order by last_processed_at ASC (NULLs first) to ensure round-robin
        rows = conn.execute(
            "SELECT * FROM topics WHERE is_active = 1 ORDER BY last_processed_at ASC LIMIT ?", 
            (batch_size,)
        ).fetchall()
        
        topics = [dict(r) for r in rows]
        
        # Mark as processed now
        now = datetime.now().isoformat()
        for t in topics:
            conn.execute("UPDATE topics SET last_processed_at = ? WHERE id = ?", (now, t['id']))
        
        conn.commit()
        conn.close()
        return topics

    def is_duplicate_topic(self, new_title: str, threshold: float = 0.7) -> bool:
        """Check if a title is too similar to any previously published article."""
        if not new_title: return False
        conn = get_db()
        # Check against recent 500 published titles in history
        rows = conn.execute("SELECT title FROM history ORDER BY published_at DESC LIMIT 500").fetchall()
        conn.close()
        
        for row in rows:
            sim = difflib.SequenceMatcher(None, new_title.lower(), row['title'].lower()).ratio()
            if sim > threshold: return True
        return False

    def add_to_queue(self, article_data: Dict[str, Any]) -> None:
        """Save a pending article to the database queue."""
        conn = get_db()
        article_id = datetime.now().strftime("%Y%m%d%H%M%S%f")
        conn.execute("""
            INSERT INTO articles (
                id, title, body, category_id, topic_name, image_path, 
                inline_images, source_url, tags, seo_desc, ai_tool, status, added_at
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, 'pending', ?)
        """, (
            article_id, article_data['title'], article_data['body'], 
            article_data['category_id'], article_data['topic_name'], article_data['image_path'],
            json.dumps(article_data.get('inline_images', [])), 
            article_data['source_url'], json.dumps(article_data.get('tags', [])),
            article_data.get('seo_desc', ''), article_data.get('ai_tool', 'unknown'),
            datetime.now().isoformat()
        ))
        conn.commit()
        conn.close()

    def get_queue(self) -> List[Dict[str, Any]]:
        """Retrieve all articles that are still pending."""
        conn = get_db()
        rows = conn.execute("SELECT * FROM articles WHERE status = 'pending' ORDER BY added_at ASC").fetchall()
        conn.close()
        
        results = []
        for r in rows:
            d = dict(r)
            d['inline_images'] = json.loads(d['inline_images']) if d['inline_images'] else []
            d['tags'] = json.loads(d['tags']) if d['tags'] else []
            results.append(d)
        return results

    def mark_as_published(self, article_id: str, url: str) -> None:
        """Update article status and record it in history."""
        conn = get_db()
        now = datetime.now().isoformat()
        
        # 1. Update article table
        conn.execute(
            "UPDATE articles SET status = 'published', published_at = ?, published_url = ? WHERE id = ?",
            (now, url, article_id)
        )
        
        # 2. Add to history for duplicate prevention
        article = conn.execute("SELECT title, source_url FROM articles WHERE id = ?", (article_id,)).fetchone()
        if article:
            conn.execute(
                "INSERT OR IGNORE INTO history (url, title, published_at) VALUES (?, ?, ?)",
                (article['source_url'], article['title'], now)
            )
            
        conn.commit()
        conn.close()

    def has_been_published(self, url: str) -> bool:
        """Check if an article URL has already been processed."""
        conn = get_db()
        res = conn.execute("SELECT 1 FROM history WHERE url = ?", (url,)).fetchone()
        conn.close()
        return res is not None

    def record_published_url(self, url: str, title: str) -> None:
        """Manually record a URL as published to prevent duplicates."""
        conn = get_db()
        now = datetime.now().isoformat()
        conn.execute(
            "INSERT OR IGNORE INTO history (url, title, published_at) VALUES (?, ?, ?)",
            (url, title, now)
        )
        conn.commit()
        conn.close()

    def record_publish(self, topic_name: Optional[str] = None, ai_tool: str = "chatgpt") -> None:
        """Helper to record overall stats (optional, as most data is in 'articles' table)."""
        pass
