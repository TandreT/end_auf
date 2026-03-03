# ThePressUSA Auto-Journalist Bot (Pro Version)

An AI-powered, fully autonomous bot that scrapes news, rewrites it using a Hybrid AI approach (Gemini API + ChatGPT/Gemini Web), and publishes to WordPress.

## 🚀 Quick Start (Windows)

1.  **Open Terminal** (CMD or PowerShell) in the project root.
2.  **Install Dependencies**:
    ```bash
    cd thepress_bot
    pip install -r requirements.txt
    python -m playwright install chromium
    ```
3.  **Run the Bot**:
    - Simply double-click or run: `run_bot.bat`
    - Or manually:
      ```bash
      cd thepress_bot
      python desktop_app.py
      ```

## 🌟 Pro Features (New)

-   **Anti-Detect Stealth Browser**: Uses `playwright-stealth` with randomized user-agents, viewports, and non-linear Bézier curve mouse movements to bypass DataDome and Cloudflare.
-   **Trafilatura Scraping**: Intelligent text extraction that completely ignores ads, sidebars, and pop-ups for perfectly clean text.
-   **Hybrid AI Engine**: 
    - **Fast API Filtering**: Uses Gemini API (`api_assistant.py`) to instantly check if an article is worth rewriting (ignores clickbait) and to generate SEO tags/metadata.
    - **Heavy Lifting Web AI**: Uses your browser session (ChatGPT/Gemini) for deep, long-form rewriting to avoid API costs and copyright issues.
-   **SQLite Database**: Replaced fragile JSON state with a robust local SQLite database (`bot_database.db`) for crash-recovery and reliable queues.
-   **Pro Desktop App**: Modern PySide6 standalone desktop application (`desktop_app.py`) replacing the simple web browser pop-up.

## 📁 Directory Structure

-   `thepress_bot/`: Main source code.
    -   `desktop_app.py`: New PySide6 Pro GUI.
    -   `app.py`: Flask Backend for the Control Panel.
    -   `main.py`: The bot's core automation loop.
    -   `api_assistant.py`: Gemini API integration for fast filtering and SEO.
    -   `scraper.py`: Advanced stealth scraping with Trafilatura.
    -   `state.py`: SQLite database manager.
    -   `bot_database.db`: Local database (auto-generated).
    -   `settings.json`: Your configuration.
    -   `static/`: Frontend files for the dashboard.