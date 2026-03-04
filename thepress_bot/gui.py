import os
import sys
import threading
import logging
import subprocess
import time
import urllib.request
import urllib.error

# Set working directory
BASE_DIR = os.path.dirname(os.path.abspath(__file__))
os.chdir(BASE_DIR)

# Redirect stdout and stderr to a log file for debugging
sys.stdout = open("gui_startup.log", "w")
sys.stderr = open("gui_errors.log", "w")

print("Starting GUI wrapper...")

sys.path.insert(0, BASE_DIR)
# Import the existing Flask app
try:
    from app import app  # type: ignore
except Exception as e:
    print(f"Failed to load Thepress bot backend: {e}")
    sys.exit(1)


def start_server():
    print("Starting Flask server...")
    # Suppress verbose Flask terminal output inside the GUI app
    log = logging.getLogger("werkzeug")
    log.setLevel(logging.ERROR)

    # CRITICAL: use_reloader=False prevents the app from restarting itself 
    # when bot.log or database changes, which causes the UI flicker.
    app.run(host="127.0.0.1", port=5000, debug=False, use_reloader=False)


if __name__ == "__main__":
    # 1. Start Flask in a background thread
    t = threading.Thread(target=start_server)
    t.daemon = True
    t.start()

    # 2. Wait for the server to be ready (up to 10 seconds)
    url = "http://127.0.0.1:5000"
    server_ready = False
    for i in range(20):
        try:
            print(f"Checking server (attempt {i + 1})...")
            urllib.request.urlopen(url, timeout=1)
            server_ready = True
            print("Server is ready!")
            break
        except urllib.error.HTTPError as e:
            if e.code == 401:
                print("Server is ready (Authentication required)!")
                server_ready = True
                break
            print(f"Server returned error {e.code}: {e.reason}")
            time.sleep(0.5)
        except Exception as e:
            print(f"Server not ready yet: {e}")
            time.sleep(0.5)

    if not server_ready:
        print("Error: Flask server failed to start within 10 seconds.")
        sys.exit(1)

    # 3. Launch Edge or Chrome in native "App" mode
    edge_path = r"C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe"
    chrome_path = r"C:\Program Files\Google\Chrome\Application\chrome.exe"

    import tempfile

    profile_dir = os.path.join(tempfile.gettempdir(), "thepress_bot_profile")

    process = None
    if os.path.exists(edge_path):
        process = subprocess.Popen(
            [edge_path, f"--app={url}", f"--user-data-dir={profile_dir}"]
        )
    elif os.path.exists(chrome_path):
        process = subprocess.Popen(
            [chrome_path, f"--app={url}", f"--user-data-dir={profile_dir}"]
        )
    else:
        # Fallback to default browser
        import webbrowser

        webbrowser.open(url)

    # 4. Keep the server alive until the user closes the app window
    if process:
        process.wait()  # Wait until user closes the window
    else:
        try:
            while True:
                time.sleep(1)
        except KeyboardInterrupt:
            pass
