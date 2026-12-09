@echo off
rem Sends two sample services inside one test MPTS to udp://127.0.0.1:6001.
cd /d "%~dp0"
echo Test MPTS running on udp://127.0.0.1:6001 . Press Ctrl+C to stop.
ffmpeg\bin\ffmpeg.exe -re -f lavfi -i testsrc2=size=720x576:rate=25 -f lavfi -i sine=frequency=440:sample_rate=48000 -re -f lavfi -i testsrc2=size=720x576:rate=25 -f lavfi -i sine=frequency=880:sample_rate=48000 -map 0:v:0 -map 1:a:0 -map 2:v:0 -map 3:a:0 -c:v libx264 -preset ultrafast -tune zerolatency -b:v 1500k -g 25 -pix_fmt yuv420p -c:a aac -b:a 96k -program "title=Test News:program_num=101:st=0:st=1" -program "title=Test Sports:program_num=102:st=2:st=3" -f mpegts "udp://127.0.0.1:6001?pkt_size=1316"
pause
