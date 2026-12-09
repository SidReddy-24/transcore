@echo off
setlocal
cd /d "%~dp0"
echo Preparing TransCore's bundled desktop runtime...
powershell.exe -NoProfile -ExecutionPolicy Bypass -Command "$root = '%~dp0'; Get-ChildItem -LiteralPath (Join-Path $root '_internal') -Recurse -File | Unblock-File -ErrorAction SilentlyContinue"
if not exist "TransCore.exe" (
  echo TransCore.exe was not found. Extract the complete TransCore package first.
  pause
  exit /b 1
)
start "TransCore" "%~dp0TransCore.exe"
endlocal
