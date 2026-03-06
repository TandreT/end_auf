"""
ThepressDe Auto-Journalist - Flask Control Panel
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

app = Flask(__name__, static_folder='static')
BASE_DIR = os.path.dirname(os.path.abspath(__file__))
SETTINGS_FILE = os.path.join(BASE_DIR, "settings.json")

# Global lock for process management
_process_lock = threading.Lock()
bot_process = None

def get_settings() -> Dict[str, Any]:
    if not os.path.exists(SETTINGS_FILE): 
        return {}
    try:
        with open(SETTINGS_FILE, "r", encoding="utf-8") as f:
            return json.load(f)
    except Exception:
        return {}

def save_settings(data: Dict[str, Any]) -> bool:
    try:
        with open(SETTINGS_FILE, "w", encoding="utf-8") as f:
            json.dump(data, f, indent=2, ensure_ascii=False)
        return True
    except Exception as e:
        app.logger.error(f"Failed to save settings: {e}")
        return False

@app.route('/')
def index():
    return send_from_directory(app.static_folder, 'index.html')

@app.route('/api/settings', methods=['GET', 'POST'])
def handle_settings():
    if request.method == 'POST':
        if not request.is_json:
            return jsonify({"error": "Invalid JSON"}), 400
        success = save_settings(request.json)
        if success: return jsonify({"status": "success"}), 200
        return jsonify({"error": "Failed to write settings"}), 500
    return jsonify(get_settings())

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
                cwd=BASE_DIR, env=env
            )
            return jsonify({"status": "started"})

@app.route('/api/queue', methods=['GET'])
def get_queue():
    state = State()
    queue = state.get_queue()
    settings = get_settings()
    
    # Calculate interval in minutes
    bot_settings = settings.get("bot", {})
    interval_mins = (bot_settings.get("run_interval_hours", 0) * 60) + bot_settings.get("run_interval_minutes", 10)
    if interval_mins < 1: interval_mins = 10
    
    # Get last run time
    from datetime import datetime, timedelta
    now = datetime.now()
    last_run_str = state.data.get("last_run")
    if last_run_str:
        try:
            last_run = datetime.fromisoformat(last_run_str)
        except:
            last_run = now
    else:
        last_run = now

    # If last run was too long ago, we don't force 'now' every time.
    # Instead, we should use the state's last_run as is.
    # If there is NO last_run, only then we use now.
    if not last_run_str:
        last_run = now

    # Filter pending articles to calculate their schedule
    pending_count = 0
    for item in queue:
        # Convert absolute paths to relative URLs for the frontend
        if "image_path" in item and item["image_path"]:
            item["image_url"] = "/static/uploads/" + os.path.basename(item["image_path"])
        
        status = item.get("status", "pending")
        if status != "published":
            pending_count += 1
            # Calculate next publication based on last_run + interval * pending_count
            scheduled_time = last_run + timedelta(minutes=interval_mins * pending_count)
            
            # If the scheduled time is in the past, it means it's ready to be published
            # but we show a small positive buffer for the UI
            if scheduled_time < now:
                scheduled_time = now + timedelta(seconds=1)
                
            item["scheduled_at"] = int(scheduled_time.timestamp() * 1000)
            item["status"] = "pending" # Standardize status
            
    return jsonify(queue), 200

@app.route('/api/queue/update', methods=['POST'])
def update_queue():
    data = request.json
    article_id = data.get("id")
    state = State()
    queue = state.get_queue()
    
    for article in queue:
        if article.get("id") == str(article_id):
            article["title"] = data.get("title", article["title"])
            article["body"] = data.get("body", article["body"])
            article["seo_desc"] = data.get("seo_desc", article["seo_desc"])
            state._save()
            return jsonify({"status": "success"})
            
    return jsonify({"error": "Article not found"}), 404

@app.route('/api/queue/publish', methods=['POST'])
def publish_from_queue():
    article_id = request.json.get("id")
    state = State()
    article = next((a for a in state.get_queue() if a["id"] == str(article_id)), None)
    if not article: return jsonify({"error": "Article not found"}), 404
    
    try:
        # Improved event loop management
        loop = asyncio.new_event_loop()
        asyncio.set_event_loop(loop)
        url = loop.run_until_complete(publish_article(
            title=article["title"], body=article["body"], 
            category_id=article["category_id"], image_path=article["image_path"],
            source_url=article.get("source_url"), tags=article.get("tags", []), 
            seo_desc=article.get("seo_desc", "")
        ))
        loop.close()
        
        if url:
            state.record_publish(topic_name=article["topic_name"], ai_tool=article["ai_tool"])
            state.mark_as_published(article_id, url)
            return jsonify({"status": "success", "url": url})
    except Exception as e:
        log.error(f"Manual publish error: {e}")
        return jsonify({"error": str(e)}), 500
        
    return jsonify({"error": "Publish failed"}), 500

@app.route('/api/queue/delete', methods=['POST'])
def delete_from_queue():
    State().remove_from_queue(request.json.get("id"))
    return jsonify({"status": "success"})

@app.route('/api/analytics')
def get_analytics():
    return jsonify(State().data.get("analytics", {}))

@app.route('/api/logs')
def get_logs():
    log_path = os.path.join(BASE_DIR, "bot.log")
    if not os.path.exists(log_path): return jsonify({"logs": ""})
    try:
        with open(log_path, "r", encoding="utf-8") as f:
            lines = f.readlines()
            return jsonify({"logs": "".join(lines[-200:])}) # Last 200 lines
    except: return jsonify({"logs": ""})

if __name__ == '__main__':
    app.run(host='127.0.0.1', port=5000, threaded=True)
