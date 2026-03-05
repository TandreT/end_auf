import json
import os
import difflib
from datetime import datetime
from typing import List, Dict, Any, Optional

def get_config_paths():
    from config import STATE_FILE
    return STATE_FILE

class State:
    def __init__(self) -> None:
        self.state_file = get_config_paths()
        self.data: Dict[str, Any] = self._load()

    def _load(self) -> Dict[str, Any]:
        """Loads the bot state from disk."""
        default_data = {
            "last_topic_index": -1,
            "published_urls": [],
            "published_count": 0,
            "last_run": None,
            "pending_queue": [],
            "analytics": {
                "daily_stats": {},
                "topic_performance": {},
                "ai_usage": {"chatgpt": 0, "gemini": 0}
            }
        }
        if not os.path.exists(self.state_file): return default_data
        try:
            with open(self.state_file, "r", encoding="utf-8") as f:
                data = json.load(f)
                # Ensure all default keys exist
                for key, val in default_data.items():
                    if key not in data: data[key] = val
                return data
        except Exception:
            return default_data

    def _save(self) -> None:
        """Saves the current state to disk safely."""
        try:
            # Simple and robust save for Windows
            with open(self.state_file, "w", encoding="utf-8") as f:
                json.dump(self.data, f, indent=2, ensure_ascii=False)
        except Exception as e:
            from utils import log
            log.error(f"Failed to save state: {e}")

    def get_next_topic_batch(self, batch_size: int = 2) -> List[Dict[str, Any]]:
        from config import config
        topics = config.TOPICS
        if not topics: return []
        
        last_idx = self.data.get("last_topic_index", -1)
        selected = []
        
        for _ in range(batch_size):
            last_idx = (last_idx + 1) % len(topics)
            selected.append(topics[last_idx])
            
        self.data["last_topic_index"] = last_idx
        self._save()
        return selected

    def is_duplicate_topic(self, new_title: str, threshold: Optional[float] = None) -> bool:
        """Checks if a similar title has already been published."""
        if threshold is None:
            try:
                from config import config
                threshold = config.SIMILARITY_THRESHOLD
            except: threshold = 0.7
            
        if not new_title: return False
        
        for entry in self.data.get("published_urls", []):
            title_to_check = ""
            if isinstance(entry, str): title_to_check = entry
            elif isinstance(entry, dict): title_to_check = entry.get("title", "")
            
            if not title_to_check: continue
            
            sim = difflib.SequenceMatcher(None, new_title.lower(), title_to_check.lower()).ratio()
            if sim > threshold: return True
        return False

    def add_to_queue(self, article_data: Dict[str, Any]) -> None:
        article_data["id"] = datetime.now().strftime("%Y%m%d%H%M%S%f")
        article_data["added_at"] = datetime.now().isoformat()
        self.data.setdefault("pending_queue", []).append(article_data)
        self._save()

    def get_queue(self) -> List[Dict[str, Any]]:
        return self.data.get("pending_queue", [])

    def remove_from_queue(self, article_id: str) -> None:
        self.data["pending_queue"] = [a for a in self.data.get("pending_queue", []) if a.get("id") != str(article_id)]
        self._save()

    def has_been_published(self, url: str) -> bool:
        """Checks if a URL has already been scraped or published."""
        clean_url = url.split('?')[0].split('#')[0].strip().lower()
        for entry in self.data.get("published_urls", []):
            entry_url = ""
            if isinstance(entry, str): entry_url = entry
            elif isinstance(entry, dict): entry_url = entry.get("url", "")
            
            if entry_url.split('?')[0].split('#')[0].strip().lower() == clean_url:
                return True
        return False

    def record_published_url(self, url: str, title: str) -> None:
        """Records a URL to prevent duplicate scraping."""
        self.data.setdefault("published_urls", []).append({
            "url": url, 
            "title": title, 
            "date": datetime.now().isoformat()
        })
        # Keep only the last 500 URLs to save memory/disk
        self.data["published_urls"] = self.data["published_urls"][-500:]
        self._save()

    def mark_as_published(self, article_id: str, url: str) -> None:
        for article in self.data.get("pending_queue", []):
            if article.get("id") == str(article_id):
                article["status"] = "published"
                article["published_url"] = url
                break
        self._save()

    def record_publish(self, topic_name: Optional[str] = None, ai_tool: str = "chatgpt") -> None:
        self.data["published_count"] = self.data.get("published_count", 0) + 1
        self.data["last_run"] = datetime.now().isoformat()
        an = self.data.setdefault("analytics", {})
        today = datetime.now().strftime("%Y-%m-%d")
        ds = an.setdefault("daily_stats", {})
        ds[today] = ds.get(today, 0) + 1
        if topic_name:
            tp = an.setdefault("topic_performance", {})
            tp[topic_name] = tp.get(topic_name, 0) + 1
        ai = an.setdefault("ai_usage", {})
        ai[ai_tool.lower()] = ai.get(ai_tool.lower(), 0) + 1
        self._save()
