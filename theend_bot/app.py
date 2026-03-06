"""
ThepressDe Auto-Journalist - Flask Control Panel (SQLite Version)
Enterprise-grade API server for bot management.
"""
import json
import os
import subprocess
import sys
import asyncio
import threading
from typing import Dict, Any, Tuple
from flask import Flask, request, jsonify, send_from_directory
from state import State
from publisher import publish_article
from utils import log
from database import get_db, save_setting, get_setting

app = Flask(__name__, static_folder='static')
BASE_DIR = os.path.dirname(os.path.abspath(__file__))

# Global lock for process management
_process_lock = threading.Lock()
bot_process = None

def get_all_settings() -> Dict[str, Any]:
    """Retrieves all settings from SQLite in a format the frontend expects."""
    conn = get_db()
    rows = conn.execute("SELECT key, value FROM settings").fetchall()
    
    # Map flat SQL settings to the nested structure the UI expects
    settings_dict = {
        "wordpress": {
            "url": "", "username": "", "app_password": ""
        },
        "ai": {
            "tool": "chatgpt"
        },
        "bot": {
            "run_interval_hours": 1, "run_interval_minutes": 0, "headless_mode": False, "auto_publish": True
        },
        "advanced": {
            "similarity_threshold": 0.7, "min_article_len": 600
        },
        "topics": []
    }
    
    # Fill settings
    data = {row['key']: row['value'] for row in rows}
    
    settings_dict["wordpress"]["url"] = data.get("wp_url", "")
    settings_dict["wordpress"]["username"] = data.get("wp_user", "")
    settings_dict["wordpress"]["app_password"] = data.get("wp_pass", "")
    settings_dict["ai"]["tool"] = data.get("ai_tool", "chatgpt")
    settings_dict["bot"]["run_interval_minutes"] = int(data.get("interval_min", 60))
    settings_dict["bot"]["auto_publish"] = data.get("auto_publish", "1") == "1"
    settings_dict["advanced"]["similarity_threshold"] = float(data.get("sim_threshold", 0.7))
    settings_dict["advanced"]["min_article_len"] = int(data.get("min_len", 600))

    settings_dict["prompts"] = {
        "article": data.get("prompt_article", ""),
        "title": data.get("prompt_title", ""),
        "seo": data.get("prompt_seo", ""),
        "fact_check": data.get("prompt_fact_check", "")
    }

    # Fill Topics
    topics_rows = conn.execute("SELECT * FROM topics").fetchall()
    settings_dict["topics"] = [dict(r) for r in topics_rows]
    
    conn.close()
    return settings_dict

def save_all_settings(data: Dict[str, Any]) -> bool:
    """Saves settings from the frontend back to SQLite."""
    try:
        # Save nested fields
        wp = data.get("wordpress", {})
        save_setting("wp_url", wp.get("url", ""))
        save_setting("wp_user", wp.get("username", ""))
        save_setting("wp_pass", wp.get("app_password", ""))
        
        ai = data.get("ai", {})
        save_setting("ai_tool", ai.get("tool", "chatgpt"))
        
        bot = data.get("bot", {})
        save_setting("interval_min", bot.get("run_interval_minutes", 60))
        save_setting("auto_publish", "1" if bot.get("auto_publish", True) else "0")
        
        adv = data.get("advanced", {})
        save_setting("sim_threshold", adv.get("similarity_threshold", 0.7))
        save_setting("min_len", adv.get("min_article_len", 600))

        prompts = data.get("prompts", {})
        save_setting("prompt_article", prompts.get("article", ""))
        save_setting("prompt_title", prompts.get("title", ""))
        save_setting("prompt_seo", prompts.get("seo", ""))
        save_setting("prompt_fact_check", prompts.get("fact_check", ""))
        
        # Save Topics (Smarter update)
        conn = get_db()
        # 1. Get current topic IDs from the incoming data
        incoming_ids = [t.get("id") for t in data.get("topics", []) if t.get("id")]
        
        # 2. Remove topics that are no longer in the list
        if incoming_ids:
            placeholders = ','.join(['?'] * len(incoming_ids))
            conn.execute(f"DELETE FROM topics WHERE id NOT IN ({placeholders})", incoming_ids)
        else:
            conn.execute("DELETE FROM topics")

        # 3. Insert or Update topics
        for t in data.get("topics", []):
            if t.get("id"):
                conn.execute("""
                    UPDATE topics SET name=?, source=?, url=?, google_topic=?, wp_category_id=?, is_active=?
                    WHERE id=?
                """, (
                    t.get("name"), t.get("source", "google"), t.get("url"), 
                    t.get("google_topic"), t.get("wp_category_id"), 
                    1 if t.get("is_active", True) else 0, t.get("id")
                ))
            else:
                conn.execute("""
                    INSERT INTO topics (name, source, url, google_topic, wp_category_id, is_active)
                    VALUES (?, ?, ?, ?, ?, ?)
                """, (
                    t.get("name"), t.get("source", "google"), t.get("url"), 
                    t.get("google_topic"), t.get("wp_category_id"), 1 if t.get("is_active", True) else 0
                ))
        conn.commit()
        conn.close()
        return True
    except Exception as e:
        app.logger.error(f"Failed to save settings to SQLite: {e}")
        return False

@app.route('/')
def index():
    return send_from_directory(app.static_folder, 'index.html')

@app.route('/api/settings', methods=['GET', 'POST'])
def handle_settings():
    if request.method == 'POST':
        success = save_all_settings(request.json)
        if success: return jsonify({"status": "success"}), 200
        return jsonify({"error": "Failed to write settings"}), 500
    return jsonify(get_all_settings())

@app.route('/api/bot/status')
def bot_status():
    global bot_process
    with _process_lock:
        is_running = bot_process is not None and bot_process.poll() is None
    return jsonify({"running": is_running})

@app.route('/api/bot/toggle', methods=['POST'])
def bot_toggle():
    global bot_process
    with _process_lock:
        if bot_process and bot_process.poll() is None:
            bot_process.terminate()
            bot_process = None
            return jsonify({"status": "stopped"})
        else:
            env = os.environ.copy()
            env["PYTHONUNBUFFERED"] = "1" 
            bot_process = subprocess.Popen(
                [sys.executable, os.path.join(BASE_DIR, "main.py")],
                cwd=BASE_DIR, env=env,
                stdout=None, stderr=None,
                bufsize=0
            )
            return jsonify({"status": "started"})

@app.route('/api/queue', methods=['GET'])
def get_queue():
    state = State()
    queue = state.get_queue()
    settings = get_all_settings()
    
    interval_mins = int(settings["bot"].get("run_interval_minutes", 60))
    if interval_mins < 1: interval_mins = 10
    
    from datetime import datetime, timedelta
    now = datetime.now()
    
    # Get last run time from DB
    last_run_str = get_setting("last_run")
    if last_run_str:
        try:
            last_run = datetime.fromisoformat(last_run_str)
        except:
            last_run = now
    else:
        last_run = now

    pending_count = 0
    for item in queue:
        if "image_path" in item and item["image_path"]:
            item["image_url"] = "/static/uploads/" + os.path.basename(item["image_path"])
        
        status = item.get("status", "pending")
        if status != "published":
            pending_count += 1
            scheduled_time = last_run + timedelta(minutes=interval_mins * pending_count)
            if scheduled_time < now:
                scheduled_time = now + timedelta(seconds=1)
            item["scheduled_at"] = int(scheduled_time.timestamp() * 1000)
            item["status"] = "pending"
            
    return jsonify(queue), 200

@app.route('/api/queue/update', methods=['POST'])
def update_queue():
    data = request.json
    article_id = data.get("id")
    conn = get_db()
    conn.execute(
        "UPDATE articles SET title = ?, body = ?, seo_desc = ? WHERE id = ?",
        (data.get("title"), data.get("body"), data.get("seo_desc"), article_id)
    )
    conn.commit()
    conn.close()
    return jsonify({"status": "success"})

@app.route('/api/queue/publish', methods=['POST'])
def publish_from_queue():
    article_id = request.json.get("id")
    state = State()
    queue = state.get_queue()
    article = next((a for a in queue if str(a["id"]) == str(article_id)), None)
    if not article: return jsonify({"error": "Article not found"}), 404
    
    try:
        loop = asyncio.new_event_loop()
        asyncio.set_event_loop(loop)
        url = loop.run_until_complete(publish_article(
            title=article["title"], body=article["body"], 
            category_id=article["category_id"], image_path=article["image_path"],
            source_url=article.get("source_url"), tags=article.get("tags", []), 
            seo_desc=article.get("seo_desc", ""),
            inline_images=article.get("inline_images", [])
        ))
        loop.close()
        
        if url:
            state.mark_as_published(article_id, url)
            return jsonify({"status": "success", "url": url})
    except Exception as e:
        log.error(f"Manual publish error: {e}")
        return jsonify({"error": str(e)}), 500
        
    return jsonify({"error": "Publish failed"}), 500

@app.route('/api/queue/delete', methods=['POST'])
def delete_from_queue():
    article_id = request.json.get("id")
    conn = get_db()
    conn.execute("DELETE FROM articles WHERE id = ?", (article_id,))
    conn.commit()
    conn.close()
    return jsonify({"status": "success"})

@app.route('/api/analytics')
def get_analytics():
    conn = get_db()
    pub_count = conn.execute("SELECT COUNT(*) FROM history").fetchone()[0]
    pending_count = conn.execute("SELECT COUNT(*) FROM articles WHERE status = 'pending'").fetchone()[0]
    
    # Topic performance
    topic_perf = conn.execute("SELECT topic_name, COUNT(*) as count FROM articles WHERE status = 'published' GROUP BY topic_name").fetchall()
    
    analytics = {
        "published_count": pub_count,
        "pending_count": pending_count,
        "topic_performance": {r['topic_name']: r['count'] for r in topic_perf},
        "ai_usage": {"unknown": pub_count} # We'd need more logic to track this exactly
    }
    conn.close()
    return jsonify(analytics)

@app.route('/api/logs')
def get_logs():
    log_path = os.path.join(BASE_DIR, "bot.log")
    if not os.path.exists(log_path): return jsonify({"logs": ""})
    try:
        with open(log_path, "r", encoding="utf-8") as f:
            lines = f.readlines()
            return jsonify({"logs": "".join(lines[-200:])})
    except: return jsonify({"logs": ""})

@app.route('/api/wp/categories')
def get_wp_categories():
    from publisher import get_categories
    import asyncio
    try:
        loop = asyncio.new_event_loop()
        asyncio.set_event_loop(loop)
        cats = loop.run_until_complete(get_categories())
        loop.close()
        return jsonify(cats)
    except Exception as e:
        return jsonify({"error": str(e)}), 500

@app.route('/api/scrape/manual', methods=['POST'])
def manual_scrape():
    data = request.json
    url = data.get("url")
    topic_name = data.get("topic_name", "Manual")
    
    if not url: return jsonify({"error": "URL is required"}), 400
    
    from state import State
    from scraper import scrape_specific_article
    from ai_rewriter import rewrite_article, fact_check
    from image_handler import get_image, process_image_with_flux
    from config import config
    
    state = State()
    
    try:
        loop = asyncio.new_event_loop()
        asyncio.set_event_loop(loop)
        
        async def process():
            article = await scrape_specific_article(url, state)
            if not article: return None, "Failed to scrape article"
            
            rewritten = await rewrite_article(article["title"], article["body"])
            if not rewritten: return None, "Failed to rewrite"
            
            checked_body = await fact_check(article["body"], rewritten["new_body"])
            rewritten["new_body"] = checked_body
            
            image_path = await get_image(article.get("featured_image"), rewritten["new_title"])
            if image_path:
                flux_path = await process_image_with_flux(image_path)
                if flux_path:
                    if os.path.exists(image_path): os.remove(image_path)
                    image_path = flux_path
            
            # Find topic ID
            conn = get_db()
            row = conn.execute("SELECT wp_category_id FROM topics WHERE name = ?", (topic_name,)).fetchone()
            cat_id = row[0] if row else 1
            conn.close()
            
            article_data = {
                "title": rewritten["new_title"],
                "body": rewritten["new_body"],
                "category_id": cat_id,
                "topic_name": topic_name,
                "image_path": image_path,
                "inline_images": article.get("inline_images", []),
                "source_url": article["source_url"],
                "tags": rewritten.get("tags", []),
                "seo_desc": rewritten.get("seo_desc", ""),
                "ai_tool": config.AI_TOOL,
                "status": "pending"
            }
            state.add_to_queue(article_data)
            return article_data, None
            
        res, err = loop.run_until_complete(process())
        loop.close()
        
        if err: return jsonify({"error": err}), 500
        return jsonify({"title": res["title"]}), 200
        
    except Exception as e:
        log.error(f"Manual scrape error: {e}")
        return jsonify({"error": str(e)}), 500

import sys

def wait_for_exit():
    print("\n" + "="*50)
    print(" >>> ?????? [ENTER] ???? ????????? ????? <<< ")
    print("="*50 + "\n")
    input()
    print("???? ????????? ?...")
    os._exit(0)

if __name__ == '__main__':
    # ???????? ??? Enter-? ???? ????? ??????? ?????
    threading.Thread(target=wait_for_exit, daemon=True).start()
    app.run(host='127.0.0.1', port=5001, threaded=True)




