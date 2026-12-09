@echo off
rem Plays a TransCore output so you can see the MPEG-2 picture. Usage: play_output.bat udp://127.0.0.1:7001
cd /d "%~dp0"
set URL=%~1
if "%URL%"=="" set URL=udp://127.0.0.1:7001
ffmpeg\bin\ffplay.exe -fflags nobuffer -window_title "TransCore output" "%URL%"
