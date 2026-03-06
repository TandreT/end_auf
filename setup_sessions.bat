@echo off
chcp 65001 > nul
title TheEnd Bot - Browser Session Setup
color 0E

echo ==================================================
echo          ԲՐԱՈՒԶԵՐԻ ԿԱՐԳԱՎՈՐՈՒՄ (LOGIN)
echo ==================================================
echo.
echo  Այս գործիքը թույլ է տալիս ձեռքով մուտք գործել
echo  Google, Yahoo, ChatGPT և այլ հաշիվներ:
echo.
echo  ԿԱՐԵՎՈՐ: Բոտը պետք է ԱՆՋԱՏՎԱԾ լինի:
echo --------------------------------------------------
echo.

cd /d "%~dp0theend_bot"
python manual_auth.py

echo.
echo Գործողությունն ավարտվեց:
pause
