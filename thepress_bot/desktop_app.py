import sys
import threading
from PySide6.QtWidgets import QApplication, QMainWindow
from PySide6.QtWebEngineWidgets import QWebEngineView
from PySide6.QtCore import QUrl
from app import app as flask_app


class MainWindow(QMainWindow):
    def __init__(self):
        super().__init__()
        self.setWindowTitle("ThePressUSA Auto-Journalist - Control Panel")
        self.resize(1200, 800)

        # Start Flask app in a separate background thread
        self.flask_thread = threading.Thread(target=self.run_flask, daemon=True)
        self.flask_thread.start()

        # Set up the WebEngineView to show the Flask app
        self.browser = QWebEngineView()
        self.browser.setUrl(QUrl("http://127.0.0.1:5000"))
        self.setCentralWidget(self.browser)

    def run_flask(self):
        # Run Flask with werkzeug server in background
        import logging

        log = logging.getLogger("werkzeug")
        log.setLevel(logging.ERROR)  # Suppress flask logs in console
        flask_app.run(host="127.0.0.1", port=5000, debug=False, use_reloader=False)


def main():
    qt_app = QApplication(sys.argv)
    window = MainWindow()
    window.show()
    sys.exit(qt_app.exec())


if __name__ == "__main__":
    main()
