@echo off
setlocal
cd /d "%~dp0"
title TransCore launcher
echo Preparing TransCore's bundled desktop runtime...
powershell.exe -NoProfile -ExecutionPolicy Bypass -Command "$root = '%~dp0'; Get-ChildItem -LiteralPath (Join-Path $root '_internal') -Recurse -File | Unblock-File -ErrorAction SilentlyContinue"
if not exist "TransCore.exe" (
  echo TransCore.exe was not found. Extract the complete TransCore package first.
  pause
  exit /b 1
)
echo Starting TransCore. Keep this window open while the app is running.
start /wait "TransCore" "%~dp0TransCore.exe"
set "APP_EXIT=%ERRORLEVEL%"
echo.
echo TransCore closed with exit code %APP_EXIT%.
echo Startup log: "%LOCALAPPDATA%\TransCore\logs\startup.log"
echo If the desktop window did not appear, send this log to support.
pause
endlocal
