@echo off
title ThePressUSA Auto-Journalist Bot - Launcher
color 0A

echo ======================================================
echo    ThePressUSA Auto-Journalist Bot (Pro Version)
echo          Initializing Secure Startup...
echo ======================================================
echo.

:: Step 1: Check for .env file
if not exist "thepress_bot\.env" (
    color 0C
    echo [ERROR] .env file is missing! 
    echo Please create thepress_bot\.env with your API keys first.
    pause
    exit /b
)

:: Step 2: Navigate to source folder
cd thepress_bot

:: Step 3: Check/Install Python Dependencies (Quietly)
echo [1/3] Checking Python dependencies...
pip install -r requirements.txt --quiet
if %errorlevel% neq 0 (
    echo [WARNING] Some dependencies failed to install. Please check your internet.
)

:: Step 4: Ensure Playwright Browsers are installed
echo [2/3] Verifying Playwright stealth browsers...
python -m playwright install chromium --with-deps >nul 2>&1

:: Step 5: Start the Desktop Application (GUI + Flask)
echo [3/3] Launching Control Panel...
echo.
echo ------------------------------------------------------
echo  The Bot is starting. You can manage everything via
echo  the GUI window that will open shortly.
echo ------------------------------------------------------
echo.

python desktop_app.py

if %errorlevel% neq 0 (
    color 0C
    echo.
    echo [CRITICAL ERROR] The bot crashed or could not start.
    echo Check the 'bot.log' file for details.
    pause
)

pause
