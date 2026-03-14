"""
ThepressDe Auto-Journalist - Flask Control Panel
Enterprise-grade API server for bot management.
"""
import json
import os
import subprocess
import sys
import asyncio
from typing import Dict, Any, Tuple
from flask import Flask, request, jsonify, send_from_directory # type: ignore
from config import config # type: ignore
from state import State # type: ignore
from publisher import publish_article # type: ignore
from utils import log # type: ignore

app = Flask(__name__, static_folder='static')
BASE_DIR = os.path.dirname(os.path.abspath(__file__))
ROOT_DIR = os.path.dirname(BASE_DIR)

# Note: Orchestrator manages bot processes now. 
# We only track the orchestrator status here.
orchestrator_process = None

def get_instance_dir(instance_name: str) -> str:
    if not instance_name:
        return BASE_DIR
    return os.path.join(ROOT_DIR, "instances", instance_name)

def get_settings(instance_name: str = "") -> Dict[str, Any]:
    target_dir = get_instance_dir(instance_name)
    if instance_name:
        settings_file = os.path.join(target_dir, "config", "settings.json")
    else:
        settings_file = os.path.join(BASE_DIR, "settings.json")
        
    if not os.path.exists(settings_file): 
        return {}
    try:
        with open(settings_file, "r", encoding="utf-8") as f:
            return json.load(f)
    except Exception:
        return {}

def save_settings(data: Dict[str, Any], instance_name: str = "") -> bool:
    target_dir = get_instance_dir(instance_name)
    if instance_name:
        settings_file = os.path.join(target_dir, "config", "settings.json")
        os.makedirs(os.path.dirname(settings_file), exist_ok=True)
    else:
        settings_file = os.path.join(BASE_DIR, "settings.json")
        
    try:
        with open(settings_file, "w", encoding="utf-8") as f:
            json.dump(data, f, indent=2, ensure_ascii=False)
        return True
    except Exception as e:
        app.logger.error(f"Failed to save settings: {e}")
        return False

# --- Instance Context Helper ---
def with_instance_env(func):
    def wrapper(*args, **kwargs):
        instance_name = request.args.get('instance') or request.headers.get('X-Instance')
        if instance_name:
            os.environ["BOT_INSTANCE_NAME"] = instance_name
        else:
            os.environ.pop("BOT_INSTANCE_NAME", None)
        
        # Ensure config is reloaded for this specific instance/context
        from config import refresh_config
        refresh_config()
        
        return func(*args, **kwargs)
    wrapper.__name__ = func.__name__
    return wrapper

@app.route('/')
def index():
    return send_from_directory(app.static_folder, 'index.html')

@app.route('/api/instances', methods=['GET'])
def get_instances():
    instances_dir = os.path.join(ROOT_DIR, "instances")
    if not os.path.exists(instances_dir):
        os.makedirs(instances_dir, exist_ok=True)
        return jsonify([])
    # Filter valid workspaces, ignore system folders and trash
    instances = [d for d in os.listdir(instances_dir) 
                 if os.path.isdir(os.path.join(instances_dir, d)) 
                 and not d.startswith("__trash_") 
                 and d not in ["__pycache__", ".vscode"]]
    return jsonify(instances)

@app.route('/api/instances/create', methods=['POST'])
def create_instance():
    name = request.json.get("name", "").strip()
    if not name: return jsonify({"error": "Name required"}), 400
    
    import re
    safe_name = re.sub(r'[^a-zA-Z0-9_-]', '', name)
    if not safe_name: return jsonify({"error": "Invalid workspace name"}), 400
    
    target_dir = os.path.join(ROOT_DIR, "instances", safe_name)
    if os.path.exists(target_dir): return jsonify({"error": "Workspace already exists"}), 400
    
    try:
        # Create full structure
        for sub in ["config", "data", "logs", "static/uploads", "browser"]:
            os.makedirs(os.path.join(target_dir, sub), exist_ok=True)
        
        # Initialize default settings
        default_settings = get_settings("")
        save_settings(default_settings, safe_name)
        
        return jsonify({"status": "success", "name": safe_name})
    except Exception as e:
        return jsonify({"error": str(e)}), 500

@app.route('/api/instances/delete', methods=['POST'])
def delete_instance():
    try:
        data = request.json
        name = data.get("name")
        if not name or name.lower() in ["", "default", "thepress_bot"]: 
            return jsonify({"error": "Invalid workspace name"}), 400
        
        target_dir = os.path.normpath(os.path.join(ROOT_DIR, "instances", name))
        if not os.path.exists(target_dir): 
            return jsonify({"error": "Workspace directory not found"}), 404

        import subprocess
        import uuid
        import psutil
        import gc
        from state import State

        # 1. Kill orchestrator safely first
        for p in psutil.process_iter(['name', 'environ', 'cmdline']):
            try:
                env = p.info.get('environ') or {}
                cmd = ' '.join(p.info.get('cmdline') or []).lower()
                if env.get('BOT_INSTANCE_NAME') == name and 'orchestrator.py' in cmd:
                    p.kill()
            except: pass
            
        # 2. Force SQLite cleanup so Flask releases the file lock
        State.shutdown_instance(name)
        gc.collect()

        # 3. Create a unique batch file to avoid conflicts
        job_id = str(uuid.uuid4())[:8]
        bat_path = os.path.join(ROOT_DIR, f"kill_and_delete_{job_id}.bat")
        
        # We use an aggressive batch script with retries for OS-level locks
        with open(bat_path, "w") as f:
            f.write(f"""@echo off
title ThepressBot Janitor
echo Waiting for Python handles to release...
timeout /t 2 /nobreak > nul

set count=0
:retry
echo Attempting to delete {name}...
rd /s /q "{target_dir}" > nul 2>&1
if not exist "{target_dir}" goto success

timeout /t 2 /nobreak > nul
set /a count+=1
if %count% leq 10 goto retry

:: If it still exists, it means it's really stuck, try rename then delete as last resort
if exist "{target_dir}" (
    ren "{target_dir}" "__trash_{name}_{job_id}"
    rd /s /q "{os.path.join(ROOT_DIR, f"__trash_{name}_{job_id}")}" > nul 2>&1
)

:success
echo Done.
del "%~f0"
""")

        # Execute the batch file in a new hidden window
        subprocess.Popen(
            ["cmd.exe", "/c", bat_path],
            creationflags=subprocess.CREATE_NEW_CONSOLE if sys.platform == "win32" else 0,
            close_fds=True
        )

        return jsonify({
            "status": "success", 
            "message": f"Workspace '{name}' is being deleted by the system janitor."
        })

    except Exception as e:
        app.logger.error(f"Critical error in delete_instance: {str(e)}")
        return jsonify({"error": f"System crash during delete: {str(e)}"}), 500

@app.route('/api/bot/activity')
def bot_activity():
    try:
        # Status file is in core_engine/status.json
        status_path = os.path.join(ROOT_DIR, "core_engine", "status.json")
        if os.path.exists(status_path):
            with open(status_path, "r") as f:
                return jsonify(json.load(f))
    except: pass
    return jsonify({"active_instances": []})

@app.route('/api/bot/manual-run', methods=['POST'])
@with_instance_env
def manual_run():
    instance = os.environ.get("BOT_INSTANCE_NAME", "")
    env = os.environ.copy()
    env["BOT_INSTANCE_NAME"] = instance
    env["RUN_ONCE"] = "1"
    env["PYTHONUNBUFFERED"] = "1"
    
    # Launch main.py for this instance
    try:
        subprocess.Popen(
            [sys.executable, os.path.join(BASE_DIR, "main.py")],
            cwd=BASE_DIR,
            env=env,
            creationflags=subprocess.CREATE_NEW_CONSOLE if sys.platform == "win32" else 0
        )
        return jsonify({"status": "success", "message": f"Manual cycle started for {instance or 'Default'}"})
    except Exception as e:
        return jsonify({"error": str(e)}), 500

@app.route('/api/ai/test', methods=['POST'])
@with_instance_env
def test_ai():
    # We use a separate thread/loop for AI test to not block Flask
    try:
        from ai_rewriter import rewrite_article
        
        # Simple test rewrite
        loop = asyncio.new_event_loop()
        asyncio.set_event_loop(loop)
        res = loop.run_until_complete(rewrite_article("Health Check", "This is a test article to verify AI engine connectivity."))
        loop.close()
        
        if res and res.get("new_body"):
            return jsonify({"status": "success", "message": "AI Engine is active and responding."})
        return jsonify({"status": "error", "message": "AI returned empty or invalid response."}), 500
    except Exception as e:
        return jsonify({"status": "error", "message": str(e)}), 500

@app.route('/api/history')
@with_instance_env
def get_history():
    import sqlite3
    state = State()
    try:
        with sqlite3.connect(state.db_path) as conn:
            cursor = conn.cursor()
            cursor.execute("SELECT url, title, date FROM published_urls ORDER BY date DESC LIMIT 100")
            rows = cursor.fetchall()
            return jsonify([{"url": r[0], "title": r[1], "date": r[2]} for r in rows])
    except Exception as e:
        return jsonify({"error": str(e)}), 500

@app.route('/api/history/clear', methods=['POST'])
@with_instance_env
def clear_history():
    import sqlite3
    state = State()
    try:
        with sqlite3.connect(state.db_path) as conn:
            conn.execute("DELETE FROM published_urls")
            conn.commit()
        return jsonify({"status": "success"})
    except Exception as e:
        return jsonify({"error": str(e)}), 500

@app.route('/api/settings', methods=['GET', 'POST'])
@with_instance_env
def handle_settings():
    instance = os.environ.get("BOT_INSTANCE_NAME", "")
    if request.method == 'POST':
        if not request.is_json:
            return jsonify({"error": "Invalid JSON"}), 400
        success = save_settings(request.json, instance)
        if success: return jsonify({"status": "success"}), 200
        return jsonify({"error": "Failed to write settings"}), 500
    return jsonify(get_settings(instance))

@app.route('/api/bot/status')
def bot_status():
    import psutil
    # Check if orchestrator is running
    is_running = False
    for p in psutil.process_iter(['name', 'cmdline']):
        try:
            if p.info['cmdline'] and 'orchestrator.py' in ' '.join(p.info['cmdline']):
                is_running = True
                break
        except: pass
    return jsonify({"running": is_running})

@app.route('/api/bot/toggle', methods=['POST'])
def bot_toggle():
    import psutil
    
    # Find orchestrator
    orch_proc = None
    for p in psutil.process_iter(['name', 'cmdline']):
        try:
            if p.info['cmdline'] and 'orchestrator.py' in ' '.join(p.info['cmdline']):
                orch_proc = p
                break
        except: pass

    if orch_proc:
        orch_proc.kill()
        return jsonify({"status": "stopped"})
    else:
        env = os.environ.copy()
        env["PYTHONUNBUFFERED"] = "1" 
        subprocess.Popen(
            [sys.executable, os.path.join(ROOT_DIR, "core_engine", "orchestrator.py")],
            cwd=ROOT_DIR, env=env
        )
        return jsonify({"status": "started"})

@app.route('/api/queue', methods=['GET'])
@with_instance_env
def get_queue():
    instance = os.environ.get("BOT_INSTANCE_NAME", "")
    state = State()
    queue = state.get_queue()
    settings = get_settings(instance)
    
    # Calculate interval in minutes
    bot_settings = settings.get("bot", {})
    if not isinstance(bot_settings, dict):
        bot_settings = {}
        
    try:
        r_hours: int = int(bot_settings.get("run_interval_hours", 0))
    except (TypeError, ValueError):
        r_hours = 0
        
    try:
        r_mins: int = int(bot_settings.get("run_interval_minutes", 10))
    except (TypeError, ValueError):
        r_mins = 10
        
    interval_mins: int = (r_hours * 60) + r_mins
    if interval_mins < 1: interval_mins = 10
    
    # Get last run time
    from datetime import datetime, timedelta
    now = datetime.now()
    last_run = state.get_last_run()

    # Filter pending articles to calculate their schedule
    pending_count: int = 0
    for item in queue:
        # Convert absolute paths to relative URLs for the frontend
        if "image_path" in item and item["image_path"]:
             # For instances, images are in their own folders, but we need to route them through Flask
             item["image_url"] = f"/api/images/{os.path.basename(item['image_path'])}?instance={instance}"
        
        status = item.get("status", "pending")
        if status != "published":
            pending_count = pending_count + 1  # type: ignore
            calc_minutes: int = int(interval_mins * pending_count)  # type: ignore
            scheduled_time = last_run + timedelta(minutes=calc_minutes)
            
            # Ensure we don't show negative timers or flickering
            if scheduled_time < now:
                # If overdue, show it as due in 5 seconds to avoid UI jumps
                scheduled_time = now + timedelta(seconds=5)
                
            item["scheduled_at"] = int(scheduled_time.timestamp() * 1000)
            # Keep the real status (scraped/rewritten/ready/failed etc.)
            
    return jsonify(queue), 200

@app.route('/api/images/<filename>')
@with_instance_env
def get_image(filename):
    instance = os.environ.get("BOT_INSTANCE_NAME", "")
    target_dir = get_instance_dir(instance)
    uploads_dir = os.path.join(target_dir, "static", "uploads")
    return send_from_directory(uploads_dir, filename)

@app.route('/api/queue/update', methods=['POST'])
@with_instance_env
def update_queue():
    data = request.json
    article_id = data.get("id")
    state = State()
    
    try:
        state.update_queue_item(
            article_id=article_id,
            title=data.get("title", ""),
            body=data.get("body", ""),
            seo_desc=data.get("seo_desc", "")
        )
        return jsonify({"status": "success"}), 200
    except Exception as e:
        app.logger.error(f"Failed to update queue item: {e}")
        return jsonify({"error": str(e)}), 500

@app.route('/api/queue/retry', methods=['POST'])
@with_instance_env
def retry_queue_item():
    data = request.json
    article_id = data.get("id")
    previous_status = data.get("status")
    
    if not article_id or not previous_status:
        return jsonify({"error": "Missing parameters"}), 400
        
    state = State()
    try:
        state.update_queue_status(article_id, previous_status)
        return jsonify({"status": "success"}), 200
    except Exception as e:
        app.logger.error(f"Failed to retry queue item: {e}")
        return jsonify({"error": str(e)}), 500

@app.route('/api/queue/publish', methods=['POST'])
@with_instance_env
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

@app.route('/api/wordpress/test', methods=['POST'])
@with_instance_env
def test_wp_connection():
    try:
        import httpx
        import base64
        from publisher import _api, _auth
        
        # Priority: Use data from request body (testing before save)
        # Fallback: Use data from config/settings.json
        data = request.json or {}
        wp_url = data.get("url") or config.WORDPRESS_URL
        user = data.get("username") or config.WP_USERNAME
        pwd = data.get("password") or config.WP_APP_PASSWORD
        
        if not wp_url or not user or not pwd:
            return jsonify({"status": "error", "message": "Missing credentials. Enter URL, Username and Password first."}), 400

        # Clean URL
        wp_url = wp_url.strip().rstrip('/')
        api_url = f"{wp_url}/wp-json/wp/v2/users/me"
        user = user.strip()
        pwd = pwd.strip()
        
        log.info(f"Testing WP Connection for user '{user}' at {api_url}")
        
        loop = asyncio.new_event_loop()
        asyncio.set_event_loop(loop)
        
        async def do_test():
            async with httpx.AsyncClient(timeout=15.0, follow_redirects=True) as client:
                # Try standard auth
                resp = await client.get(api_url, auth=(user, pwd))
                
                # Try explicit Basic header if 401
                if resp.status_code == 401:
                    auth_str = f"{user}:{pwd}"
                    encoded = base64.b64encode(auth_str.encode()).decode()
                    resp = await client.get(api_url, headers={"Authorization": f"Basic {encoded}"})
                
                return resp
        
        resp = loop.run_until_complete(do_test())
        loop.close()
        
        if resp.status_code == 200:
            user_data = resp.json()
            return jsonify({
                "status": "success", 
                "message": f"Verified! Connected as: {user_data.get('name')} (@{user_data.get('slug')})"
            })
        elif resp.status_code == 401:
            return jsonify({
                "status": "error",
                "message": "401 Unauthorized: Invalid Username or App Password. Check for extra spaces."
            }), 401
        else:
            return jsonify({
                "status": "error",
                "message": f"Server responded with status {resp.status_code}"
            }), resp.status_code
            
    except Exception as e:
        log.error(f"WP Test Exception: {e}")
        return jsonify({"status": "error", "message": f"Connection Error: {str(e)}"}), 500

@app.route('/api/queue/bulk-publish', methods=['POST'])
@with_instance_env
def bulk_publish():
    ids = request.json.get("ids", [])
    if not ids: return jsonify({"error": "No IDs provided"}), 400
    
    state = State()
    queue = state.get_queue()
    results = {"success": 0, "failed": 0, "urls": []}
    
    # Process sequentially to avoid DB and API issues
    loop = asyncio.new_event_loop()
    asyncio.set_event_loop(loop)
    
    for aid in ids:
        article = next((a for a in queue if a["id"] == str(aid)), None)
        if not article: continue
        
        try:
            url = loop.run_until_complete(publish_article(
                title=article["title"], body=article["body"], 
                category_id=article["category_id"], image_path=article["image_path"],
                source_url=article.get("source_url"), tags=article.get("tags", []), 
                seo_desc=article.get("seo_desc", "")
            ))
            if url:
                state.record_publish(topic_name=article["topic_name"], ai_tool=article["ai_tool"])
                state.mark_as_published(aid, url)
                results["success"] += 1
                results["urls"].append(url)
            else:
                results["failed"] += 1
        except Exception as e:
            log.error(f"Bulk publish error for {aid}: {e}")
            results["failed"] += 1
            
    loop.close()
    return jsonify(results)

@app.route('/api/queue/delete', methods=['POST'])
@with_instance_env
def delete_from_queue():
    article_id = request.json.get("id")
    if article_id:
        State().remove_from_queue(article_id)
        return jsonify({"status": "success"})
    return jsonify({"error": "No ID provided"}), 400

@app.route('/api/queue/clear', methods=['POST'])
@with_instance_env
def clear_queue():
    try:
        State().clear_queue()
        return jsonify({"status": "success"}), 200
    except Exception as e:
        app.logger.error(f"Failed to clear queue: {e}")
        return jsonify({"error": str(e)}), 500

@app.route('/api/queue/stats', methods=['GET'])
@with_instance_env
def get_queue_stats():
    state = State()
    queue = state.get_queue()
    stats = {
        "scraped": 0,
        "rewritten": 0,
        "ready": 0,
        "published": 0,
        "failed": 0
    }
    for item in queue:
        status = item.get("status", "")
        if status in stats:
            stats[status] += 1
        elif status.startswith("failed"):
            stats["failed"] += 1
            
    return jsonify(stats), 200

@app.route('/api/analytics')
@with_instance_env
def get_analytics():
    return jsonify(State().get_analytics())

@app.route('/api/logs')
@with_instance_env
def get_logs():
    instance = os.environ.get("BOT_INSTANCE_NAME", "")
    
    # Check for special system log request
    if request.args.get('instance') == "__system__":
        log_path = os.path.join(ROOT_DIR, "core_engine", "master.log")
    elif instance:
        log_path = os.path.join(get_instance_dir(instance), "logs", "bot.log")
    else:
        log_path = os.path.join(BASE_DIR, "bot.log")
        
    if not os.path.exists(log_path): return jsonify({"logs": f"Log file not found at: {log_path}"})
    try:
        from collections import deque
        with open(log_path, "r", encoding="utf-8") as f:
            lines = deque(f, maxlen=200)
            return jsonify({"logs": "".join(lines)}) # Last 200 lines
    except: return jsonify({"logs": "Error reading logs"})

if __name__ == '__main__':
    app.run(host='127.0.0.1', port=5000, threaded=True)
