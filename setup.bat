@echo off
cd /d "%~dp0"
echo === TransCore setup ===
set PY=
where py >nul 2>nul && set PY=py -3
if not defined PY ( where python >nul 2>nul && set PY=python )
if not defined PY (
  echo Python 3.10 or newer is required. Install it from https://www.python.org/downloads/windows/
  echo Tick "Add python.exe to PATH" in the installer, then run setup.bat again.
  pause & exit /b 1
)
if not exist .venv\Scripts\python.exe %PY% -m venv .venv
.venv\Scripts\python.exe -m pip install --upgrade pip
.venv\Scripts\python.exe -m pip install -r requirements.txt
if errorlevel 1 ( echo Package install failed. Check the internet connection. & pause & exit /b 1 )
if exist ffmpeg\bin\ffmpeg.exe goto done
echo Downloading FFmpeg ...
powershell -NoProfile -ExecutionPolicy Bypass -Command "$ProgressPreference=SilentlyContinue; Invoke-WebRequest -Uri https://www.gyan.dev/ffmpeg/builds/ffmpeg-release-essentials.zip -OutFile ffmpeg.zip; Expand-Archive -Force ffmpeg.zip ffmpeg_tmp; $d = Get-ChildItem ffmpeg_tmp -Directory | Select-Object -First 1; Move-Item $d.FullName ffmpeg; Remove-Item ffmpeg.zip; Remove-Item ffmpeg_tmp -Recurse"
if not exist ffmpeg\bin\ffmpeg.exe (
  echo FFmpeg download failed. Download "ffmpeg-release-essentials.zip" from https://www.gyan.dev/ffmpeg/builds/
  echo and unzip it so that ffmpeg\bin\ffmpeg.exe exists inside this folder.
  pause & exit /b 1
)
:done
echo.
echo Setup complete. Now run start.bat
pause
