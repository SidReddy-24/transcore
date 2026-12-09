@echo off
cd /d "%~dp0"
if not exist .venv\Scripts\python.exe ( echo Run setup.bat first. & pause & exit /b 1 )
start "" cmd /c "timeout /t 4 >nul & start http://127.0.0.1:8080"
echo TransCore is running. Keep this window open. Press Ctrl+C to stop.
.venv\Scripts\python.exe -m transcore -c channels.yaml
pause
