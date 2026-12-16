@echo off
chcp 65001 >nul
title PS4 Live Share - fermer cette fenetre arrete la reception
python "%~dp0hebergement\maison\regarder.py" --internet --diagnostic %*
echo.
pause
