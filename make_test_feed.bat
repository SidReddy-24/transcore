@echo off
rem Sends a test H.264 feed to udp://127.0.0.1:6001 so you can demo without a real source.
cd /d "%~dp0"
echo Test feed running on udp://127.0.0.1:6001 . Press Ctrl+C to stop.
ffmpeg\bin\ffmpeg.exe -re -f lavfi -i testsrc2=size=720x576:rate=25 -f lavfi -i sine=frequency=440:sample_rate=48000 -c:v libx264 -preset ultrafast -tune zerolatency -b:v 1500k -g 25 -pix_fmt yuv420p -c:a aac -b:a 96k -f mpegts "udp://127.0.0.1:6001?pkt_size=1316"
pause
