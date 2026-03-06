import os
import sys
import threading
import time
import webbrowser
from app import app

def open_browser():
    # Wait for the server to start
    time.sleep(2)
    webbrowser.open("http://127.0.0.1:5000")

if __name__ == "__main__":
    # Start browser in a separate thread
    threading.Thread(target=open_browser, daemon=True).start()
    
    # Start the Flask server
    # We set debug=False for the production EXE
    app.run(host='127.0.0.1', port=5000, debug=False)
