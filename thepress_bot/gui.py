import os
import sys
import threading
import logging
import time
from PyQt5.QtWidgets import QApplication, QMainWindow
from PyQt5.QtWebEngineWidgets import QWebEngineView
from PyQt5.QtCore import QUrl
from PyQt5.QtGui import QIcon

# Set working directory
BASE_DIR = os.path.dirname(os.path.abspath(__file__))
os.chdir(BASE_DIR)

# Redirect stdout and stderr to a log file for debugging
sys.stdout = open("gui_startup.log", "w")
sys.stderr = open("gui_errors.log", "w")

print("Starting Desktop GUI...")

sys.path.insert(0, BASE_DIR)
# Import the existing Flask app
try:
    from app import app  # type: ignore
except Exception as e:
    print(f"Failed to load Thepress bot backend: {e}")
    sys.exit(1)

def start_server():
    print("Starting Flask server...")
    # Suppress verbose Flask terminal output
    log = logging.getLogger('werkzeug')
    log.setLevel(logging.ERROR)
    app.run(host='127.0.0.1', port=5000, debug=False, use_reloader=False)

class MainWindow(QMainWindow):
    def __init__(self):
        super().__init__()
        self.setWindowTitle("ThepressDe Auto-Journalist")
        self.resize(1200, 800)
        
        # Set icon
        icon_path = os.path.join(BASE_DIR, "app_icon.ico")
        if os.path.exists(icon_path):
            self.setWindowIcon(QIcon(icon_path))
            
        self.browser = QWebEngineView()
        self.browser.setUrl(QUrl("http://127.0.0.1:5000"))
        self.setCentralWidget(self.browser)

if __name__ == '__main__':
    # 1. Start Flask in a background thread
    server_thread = threading.Thread(target=start_server)
    server_thread.daemon = True
    server_thread.start()
    
    # 2. Wait a bit for the server to start
    time.sleep(2)
    
    # 3. Start PyQt Application
    qt_app = QApplication(sys.argv)
    window = MainWindow()
    window.show()
    
    sys.exit(qt_app.exec_())
