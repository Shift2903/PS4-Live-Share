@echo off
chcp 65001 >nul
title Live Share Libre - fermer cette fenetre arrete la reception
where python >nul 2>nul || (echo Il faut d'abord installer Python 3 : https://www.python.org/downloads/ & echo Coche "Add python.exe to PATH" pendant l'installation. & pause & exit /b 1)
python "%~dp0libre\installer.py" %*
echo.
pause
