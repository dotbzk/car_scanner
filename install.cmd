@echo off
cd /d "%~dp0"
py -3.12 -m venv .venv || exit /b 1
.venv\Scripts\python.exe -m pip install -r requirements.txt || exit /b 1
cd web
call npm install || exit /b 1
call npm run build || exit /b 1
