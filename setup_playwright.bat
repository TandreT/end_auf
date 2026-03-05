@echo off
title ThePressBot Setup
echo ⏬ Installing Playwright Browsers...
cd thepress_bot
python -m playwright install chromium
echo ✅ Done! Browsers are ready.
pause
