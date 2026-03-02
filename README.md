# ThePressUSA Auto-Journalist Bot

An AI-powered bot that scrapes news, rewrites it using Gemini/ChatGPT, and publishes to WordPress and Social Media.

## 🚀 Quick Start (Windows)

1.  **Open Terminal** (CMD or PowerShell) in the project root.
2.  **Install Dependencies**:
    ```bash
    cd thepress_bot
    pip install -r requirements.txt
    python -m playwright install chromium
    ```
3.  **Run the Bot**:
    - You can use the helper script in the root: `run_bot.bat`
    - Or manually:
      ```bash
      cd thepress_bot
      python gui.py
      ```

## 🛠 Features

-   **RSS & Google News Support**: Fetch news from specific Google News sections or any direct RSS feed.
-   **AI Rewriting**: Uses Playwright to interact with Gemini or ChatGPT (no API keys needed, uses your browser session).
-   **WordPress Integration**: Automatically publishes to your WordPress site.
-   **Social Media**: Automatically posts to Facebook, X (Twitter), and LinkedIn with AI-generated viral content.
-   **Humanized Behavior**: Simulates real human browsing (scrolling, hovering) to avoid bot detection.
-   **Control Panel**: Web-based UI to manage all settings, topics, and logs.

## 🔒 Security

The Control Panel is secured with HTTP Basic Auth.
- **Default Username**: `admin`
- **Default Password**: `admin`
- *Change these in the Settings tab immediately!*

## 📁 Directory Structure

-   `thepress_bot/`: Main source code.
    -   `app.py`: Web Control Panel Backend.
    -   `gui.py`: Desktop UI wrapper.
    -   `main.py`: The bot's core automation loop.
    -   `static/`: Frontend files (HTML/CSS/JS).
    -   `settings.json`: Your configuration (WordPress, Prompts, Topics).
"# press_auf" 
