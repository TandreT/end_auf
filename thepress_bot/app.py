from flask import Flask, send_from_directory
import os
from api.routes import api_bp
from db.manager import db

app = Flask(__name__, static_folder="static")

# Register our Modular API Routes
app.register_blueprint(api_bp, url_prefix="/api")

@app.route("/")
def index():
    return send_from_directory(app.static_folder, "index.html")

@app.route("/static/uploads/<path:filename>")
def serve_uploads(filename):
    return send_from_directory(os.path.join(os.getcwd(), "user_data_images"), filename)

if __name__ == "__main__":
    # Ensure database is initialized
    print("ThePressBot Server Starting...")
    app.run(host="127.0.0.1", port=5000, threaded=True)
