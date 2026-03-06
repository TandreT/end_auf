from flask import Blueprint, jsonify, request, send_from_directory
from db.manager import db
import subprocess
import os
import sys
import psutil
from config import BASE_DIR, config
from utils import log

api_bp = Blueprint('api', __name__)

def is_worker_running():
    for proc in psutil.process_iter(['pid', 'name', 'cmdline']):
        try:
            cmd = proc.info.get('cmdline')
            if cmd and any('worker.py' in part for part in cmd):
                return proc.pid
        except (psutil.NoSuchProcess, psutil.AccessDenied):
            continue
    return None

@api_bp.route("/bot/status")
def get_bot_status():
    pid = is_worker_running()
    return jsonify({"running": pid is not None, "pid": pid})

@api_bp.route("/bot/toggle", methods=["POST"])
def toggle_bot():
    pid = is_worker_running()
    if pid:
        try:
            parent = psutil.Process(pid)
            for child in parent.children(recursive=True):
                child.terminate()
            parent.terminate()
            return jsonify({"status": "stopped"})
        except Exception as e:
            return jsonify({"error": str(e)}), 500
    else:
        try:
            env = os.environ.copy()
            env["PYTHONUNBUFFERED"] = "1"
            subprocess.Popen(
                [sys.executable, os.path.join(BASE_DIR, "worker.py")],
                cwd=BASE_DIR, env=env,
                creationflags=subprocess.CREATE_NEW_PROCESS_GROUP if sys.platform == 'win32' else 0
            )
            return jsonify({"status": "started"})
        except Exception as e:
            return jsonify({"error": str(e)}), 500

@api_bp.route("/settings", methods=["GET", "POST"])
def handle_settings():
    if request.method == "POST":
        data = request.json
        # Handle complex structure from UI
        if "wordpress" in data:
            db.set_setting("wp_url", data["wordpress"].get("url"))
            db.set_setting("wp_username", data["wordpress"].get("username"))
            db.set_setting("wp_app_password", data["wordpress"].get("app_password"))
        if "ai" in data:
            db.set_setting("ai_tool", data["ai"].get("tool"))
            db.set_setting("gemini_api_key", data["ai"].get("gemini_api_key"))
        if "bot" in data:
            db.set_setting("run_interval_hours", data["bot"].get("run_interval_hours"))
            db.set_setting("run_interval_minutes", data["bot"].get("run_interval_minutes"))
            db.set_setting("auto_publish", data["bot"].get("auto_publish"))
        if "topics" in data:
            # Sync user provided topics into DB
            for topic in data["topics"]:
                if topic.get("name") and topic.get("wp_category_id"):
                    db.add_topic({
                        "name": topic.get("name"),
                        "wp_category_id": topic.get("wp_category_id"),
                        "google_topic": topic.get("google_topic", ""),
                        "rss_url": topic.get("rss_url", "")
                    })
        return jsonify({"status": "success"})
    
    # Return structure expected by UI
    return jsonify({
        "wordpress": {
            "url": db.get_setting("wp_url", ""),
            "username": db.get_setting("wp_username", ""),
            "app_password": ""
        },
        "ai": {
            "tool": db.get_setting("ai_tool", "gemini"),
            "gemini_api_key": db.get_setting("gemini_api_key", ""),
        },
        "bot": {
            "run_interval_hours": db.get_setting("run_interval_hours", 1),
            "run_interval_minutes": db.get_setting("run_interval_minutes", 0),
            "auto_publish": db.get_setting("auto_publish", True)
        },
        "advanced": {
            "similarity_threshold": db.get_setting("similarity_threshold", 0.7),
            "min_article_len": db.get_setting("min_article_len", 600)
        },
        "topics": db.get_all_topics()
    })

@api_bp.route("/queue", methods=["GET"])
def get_queue():
    queue = db.get_queue()
    # Ensure UI-friendly fields
    for item in queue:
        if item.get("image_path"):
            item["image_url"] = f"/static/uploads/{os.path.basename(item['image_path'])}"
    return jsonify(queue)

@api_bp.route("/queue/publish", methods=["POST"])
def publish_item():
    article_id = request.json.get("id")
    # Logic for manual publish would go here
    return jsonify({"status": "success"})

@api_bp.route("/queue/delete", methods=["POST"])
def delete_item():
    db.remove_from_queue(request.json.get("id"))
    return jsonify({"status": "success"})

@api_bp.route("/queue/clear", methods=["POST"])
def clear_queue():
    db.clear_queue()
    return jsonify({"status": "success"})

@api_bp.route("/analytics")
def get_analytics():
    return jsonify(db.get_stats())

@api_bp.route("/logs")
def get_logs():
    log_path = os.path.join(BASE_DIR, "bot.log")
    if not os.path.exists(log_path): return jsonify({"logs": ""})
    try:
        with open(log_path, "r", encoding="utf-8") as f:
            lines = f.readlines()
            return jsonify({"logs": "".join(lines[-100:])})
    except Exception:
        return jsonify({"logs": "Error reading logs."})
