import os
import threading
import time
from flask import Flask, render_template, request, jsonify
from flask_socketio import SocketIO, emit, join_room
from core_engine.db_manager import WorkspaceDB
from core_engine.orchestrator import BotOrchestrator

app = Flask(__name__)
app.config['SECRET_KEY'] = 'enterprise_secret'
socketio = SocketIO(app, async_mode='eventlet', cors_allowed_origins="*")

# Համակարգային կառավարիչներ
orchestrator = BotOrchestrator()
BASE_DIR = os.path.dirname(os.path.abspath(__file__))

def get_all_workspaces():
    workspaces_dir = os.path.join(BASE_DIR, "workspaces")
    if not os.path.exists(workspaces_dir): return []
    return [d for d in os.listdir(workspaces_dir) if os.path.isdir(os.path.join(workspaces_dir, d))]

# --- LIVE LOG WATCHER (Background Thread) ---
def log_watcher():
    """Ֆոնային ռեժիմով ստուգում է բոլոր աշխատող Workspace-ների լոգերը:"""
    last_log_ids = {} # {workspace_name: last_id}
    
    while True:
        workspaces = get_all_workspaces()
        for ws in workspaces:
            try:
                db = WorkspaceDB(ws, root_dir=BASE_DIR)
                last_id = last_log_ids.get(ws, 0)
                
                with db._get_connection() as conn:
                    # Վերցնում ենք միայն նոր լոգերը
                    rows = conn.execute("SELECT * FROM logs WHERE id > ? ORDER BY id ASC", (last_id,)).fetchall()
                    for row in rows:
                        log_data = dict(row)
                        # Ուղարկում ենք միայն տվյալ Workspace-ի Room-ին
                        socketio.emit('new_log', log_data, room=ws)
                        last_log_ids[ws] = log_data['id']
            except: pass
        time.sleep(1) # Սպասում ենք 1 վայրկյան

# Մեկնարկում ենք Լոգերի դիտիչը
threading.Thread(target=log_watcher, daemon=True).start()

# --- ROUTES ---
@app.route('/')
def index():
    workspaces = get_all_workspaces()
    return render_template('index.html', workspaces=workspaces)

@app.route('/api/workspace/<name>/status')
def bot_status(name):
    return jsonify({"status": orchestrator.get_status(name)})

@app.route('/api/workspace/<name>/settings', methods=['GET', 'POST'])
def workspace_settings(name):
    db = WorkspaceDB(name, root_dir=BASE_DIR)
    if request.method == 'POST':
        data = request.json
        with db._get_connection() as conn:
            for k, v in data.items():
                conn.execute("INSERT OR REPLACE INTO settings (key, value) VALUES (?, ?)", (k, str(v)))
            conn.commit()
        return jsonify({"status": "success"})
    
    settings = {}
    with db._get_connection() as conn:
        rows = conn.execute("SELECT key, value FROM settings").fetchall()
        for row in rows: settings[row['key']] = row['value']
    return jsonify(settings)

# --- SOCKET EVENTS ---
@socketio.on('join')
def on_join(data):
    room = data['name']
    join_room(room)
    print(f"Client joined room: {room}")

@socketio.on('start_bot')
def handle_start(data):
    name = data['name']
    if orchestrator.start_bot(name):
        emit('status_update', {'name': name, 'status': 'running'}, broadcast=True)

@socketio.on('stop_bot')
def handle_stop(data):
    name = data['name']
    if orchestrator.stop_bot(name):
        emit('status_update', {'name': name, 'status': 'idle'}, broadcast=True)

if __name__ == '__main__':
    socketio.run(app, debug=True, port=5000)
