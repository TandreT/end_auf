import json
import sys
import os

# Ensure relative imports work if run directly
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from db.manager import db

def add_yahoo_topics():
    topics = [
        {
            "name": "Yahoo World News",
            "wp_category_id": 1,  # Change this to your actual WordPress Category ID for World News
            "google_topic": "",   # Leave blank, won't be used since we have an rss_url
            "rss_url": "https://news.yahoo.com/rss/world"
        },
        {
            "name": "Yahoo Tech News",
            "wp_category_id": 2,  # Change this to your actual WP Category ID for Tech
            "google_topic": "",
            "rss_url": "https://news.yahoo.com/rss/tech"
        },
        {
            "name": "Yahoo Finance News",
            "wp_category_id": 3,
            "google_topic": "",
            "rss_url": "https://finance.yahoo.com/news/rss"
        }
    ]

    print("Adding Yahoo RSS topics to Database...")
    for topic in topics:
        try:
            db.conn.execute(
                """INSERT OR REPLACE INTO topics (name, wp_category_id, google_topic, rss_url)
                   VALUES (?, ?, ?, ?)""",
                (topic["name"], topic["wp_category_id"], topic["google_topic"], topic["rss_url"])
            )
            print(f"✅ Added {topic['name']} -> {topic['rss_url']}")
        except Exception as e:
            print(f"❌ Failed to add {topic['name']}: {e}")

    db.conn.commit()
    print("\nDone! You can run the bot and it will use these RSS feeds.")

if __name__ == "__main__":
    add_yahoo_topics()
