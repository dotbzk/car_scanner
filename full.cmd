@echo off
cd /d "%~dp0"
if exist updates\next.exe goto desktop
if exist Insignia.exe goto desktop
.venv\Scripts\python.exe -m uvicorn main:app --host 127.0.0.1 --port 8765
pause
exit /b
:desktop
call start.cmd
