@echo off
chcp 65001 >nul
title BénéSyndic
cd /d "%~dp0"
where py >nul 2>nul && (py -3 app\serveur.py & goto fin)
where python >nul 2>nul && (python app\serveur.py & goto fin)
if exist "%LOCALAPPDATA%\Programs\Python\Python313\python.exe" ("%LOCALAPPDATA%\Programs\Python\Python313\python.exe" app\serveur.py & goto fin)
echo Python 3 est introuvable. Installez-le depuis https://www.python.org puis relancez.
:fin
if errorlevel 1 pause
