@echo off
title ThePressBot DEBUG MODE
echo Starting Bot in DEBUG MODE (Console Only)...
cd /d "%~dp0theend_bot"
set PYTHONUNBUFFERED=1
python main.py
pause
