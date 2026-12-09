TransCore v0.1 - Windows 10 demo
================================

ONE-TIME SETUP (needs internet)
 1. Install Python 3.10 or newer from python.org. Tick "Add python.exe to PATH".
 2. Unzip this folder somewhere, for example C:\TransCore
 3. Double-click setup.bat  (installs the Python packages and downloads FFmpeg)

RUN
 1. Double-click start.bat. The dashboard opens at http://127.0.0.1:8080
 2. If Windows Firewall asks, allow access on Private networks (needed for UDP/multicast).
 3. Click "Add channel" and fill in:
      Input stream  : the client's H.264 stream, e.g. udp://@239.10.1.1:5000
                      or srt://host:port, or an http://...m3u8 link
      Output stream : where MPEG-2 should go, e.g. udp://239.20.1.1:5000
      Type          : SD (1500-4000 kbps) or HD
      Rate mode     : CBR (fixed) or VBR (varies inside the range)
 4. The channel starts at once. Green "running" means it is on air.

SEE THE OUTPUT
 Double-click play_output.bat (or run: play_output.bat udp://239.20.1.1:5000)
 For a quick check on this PC, use output udp://127.0.0.1:7001 and play_output.bat.

DEMO WITHOUT A REAL FEED
 Run make_test_feed.bat (leave it open), then add a channel with
   Input udp://127.0.0.1:6001   Output udp://127.0.0.1:7001

NOTES
 - Channels you add are saved in channels.yaml and start again the next time.
 - Stop the service with Ctrl+C in the start.bat window (closing it also stops all channels).
