@echo off
setlocal
cd /d "%~dp0"
if not exist updates\next.exe goto launch
if exist Insignia.exe (
  copy /y Insignia.exe updates\previous.exe >nul || goto launch
)
move /y updates\next.exe Insignia.exe >nul || goto launch
Insignia.exe --version
if not errorlevel 1 goto launch
move /y Insignia.exe updates\failed.exe >nul
if exist updates\previous.exe copy /y updates\previous.exe Insignia.exe >nul
:launch
if exist Insignia.exe (
  Insignia.exe
) else (
  start "" "http://127.0.0.1:8765"
  py -3.12 run.py
)
pause
