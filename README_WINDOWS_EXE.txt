TransCore - Windows 10
======================
1. Unzip this folder anywhere (for example C:\TransCore). No Python needed.
2. Double-click TransCore.exe. A black window opens (keep it open) and the dashboard
   opens in your browser at http://127.0.0.1:8080
3. If Windows Firewall asks, allow access on Private networks.
4. Click "Add channel": enter the H.264 input stream, the MPEG-2 output address,
   SD or HD, CBR or VBR. The channel starts immediately.
5. To see the output: play_output.bat   (or play_output.bat udp://239.20.1.1:5000)
6. No live feed yet? Run make_test_feed.bat, then add a channel with
   input udp://127.0.0.1:6001 and output udp://127.0.0.1:7001.

Full instructions, failover setup and troubleshooting: see manual.pdf

Stop: press Ctrl+C in the black window, or close it. Channels are saved in channels.yaml.
