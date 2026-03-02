@echo off
title ThePressBot Professional Session Manager
setlocal
cd /d "%~dp0"

:: Check if python is installed
python --version >nul 2>&1
if %errorlevel% neq 0 (
    echo ❌ [ERROR] Python is not installed or not in PATH.
    pause
    exit /b
)

echo 🔐 [!] Starting session manager...
python manual_auth.py

echo.
echo ✨ [OK] Session manager closed.
pause
