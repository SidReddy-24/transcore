@echo off
rem Builds TransCore.exe (no Python needed on the client PC). Run this ONCE on a Windows 10 PC with internet.
cd /d "%~dp0"
set PY=
where py >nul 2>nul && set PY=py -3
if not defined PY ( where python >nul 2>nul && set PY=python )
if not defined PY ( echo Install Python 3.10+ first: https://www.python.org/downloads/windows/ & pause & exit /b 1 )
if not exist .venv\Scripts\python.exe %PY% -m venv .venv
.venv\Scripts\python.exe -m pip install --upgrade pip
.venv\Scripts\python.exe -m pip install -r requirements.txt pyinstaller
if errorlevel 1 ( echo Package install failed. & pause & exit /b 1 )
if exist dist rmdir /s /q dist
if exist build rmdir /s /q build
.venv\Scripts\python.exe -m PyInstaller --noconfirm --name TransCore --onedir --windowed --collect-all webview --hidden-import webview.platforms.edgechromium --add-data "transcore\static;transcore\static" run_transcore.py
if errorlevel 1 ( echo Build failed. & pause & exit /b 1 )
if not exist ffmpeg\bin\ffmpeg.exe (
  echo Downloading FFmpeg ...
  powershell -NoProfile -ExecutionPolicy Bypass -Command "$ProgressPreference=SilentlyContinue; Invoke-WebRequest -Uri https://www.gyan.dev/ffmpeg/builds/ffmpeg-release-essentials.zip -OutFile ffmpeg.zip; Expand-Archive -Force ffmpeg.zip ffmpeg_tmp; $d = Get-ChildItem ffmpeg_tmp -Directory | Select-Object -First 1; Move-Item $d.FullName ffmpeg; Remove-Item ffmpeg.zip; Remove-Item ffmpeg_tmp -Recurse"
)
if not exist ffmpeg\bin\ffmpeg.exe ( echo FFmpeg missing. Put ffmpeg\bin\ffmpeg.exe here and run again. & pause & exit /b 1 )
xcopy /E /I /Y ffmpeg dist\TransCore\ffmpeg >nul
copy /Y channels.yaml dist\TransCore\channels.yaml >nul
copy /Y make_test_feed.bat dist\TransCore\ >nul
copy /Y play_output.bat dist\TransCore\ >nul
copy /Y README_WINDOWS_EXE.txt dist\TransCore\README.txt >nul
copy /Y manual.pdf dist\TransCore\manual.pdf >nul
powershell -NoProfile -ExecutionPolicy Bypass -Command "$ProgressPreference='SilentlyContinue'; Invoke-WebRequest -Uri https://go.microsoft.com/fwlink/p/?LinkId=2124703 -OutFile dist\TransCore\WebView2Setup.exe"
copy /Y Install-WebView2.bat dist\TransCore\Install-WebView2.bat >nul
echo.
echo DONE. Give the client the folder:  dist\TransCore   (zip it).  They double-click TransCore.exe
pause
