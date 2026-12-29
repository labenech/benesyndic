@echo off
chcp 65001 >nul
title BénéSyndic
cd /d "%~dp0"
echo Recherche de Python...
rem Chaque Python trouvé est essayé : il doit démarrer, et être en version 3.10 ou plus récente.
set "ESSAI=import sys; sys.exit(sys.version_info < (3, 10))"
set "PY="
py -3 -c "%ESSAI%" >nul 2>nul && set "PY=py -3"
if not defined PY python -c "%ESSAI%" >nul 2>nul && set "PY=python"
if not defined PY for /d %%d in ("%LOCALAPPDATA%\Programs\Python\Python3*" "%ProgramFiles%\Python3*") do "%%~d\python.exe" -c "%ESSAI%" >nul 2>nul && set PY="%%~d\python.exe"
if not defined PY goto absent
%PY% app\serveur.py
if errorlevel 1 pause
exit /b
:absent
echo Python 3.10 ou plus récent est introuvable. Installez-le depuis https://www.python.org puis relancez.
pause
exit /b 1
