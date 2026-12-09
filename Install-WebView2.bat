@echo off
cd /d "%~dp0"
if not exist WebView2Setup.exe (
  echo WebView2 installer is missing. Re-download the TransCore Windows package.
  pause
  exit /b 1
)
echo Installing Microsoft Edge WebView2 Runtime...
WebView2Setup.exe /silent /install
if errorlevel 1 (
  echo WebView2 setup did not complete. Run this file as Administrator or install the Evergreen Runtime from Microsoft.
  pause
  exit /b 1
)
echo WebView2 Runtime is installed. You can now start TransCore.exe.
pause
