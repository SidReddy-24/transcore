TransCore Windows desktop app
============================

1. Extract the complete TransCore folder. If Windows offers an "Unblock" option
   in the downloaded ZIP's Properties, select it before extracting.
2. If the laptop does not already have Microsoft Edge WebView2 Runtime, run
   Install-WebView2.bat once. Internet access is required for installation.
3. Double-click TransCore.exe. If Windows reports a Python.Runtime.dll or
   Python.NET startup error, use Start-TransCore.bat; it clears Windows' download
   block from the bundled runtime files and launches the same native desktop app.
   The dashboard does not open an external browser. Keep the app open while channels run.
4. Enter the input multicast/MPTS URL and the combined output multicast URL.
   Select the Ethernet IPv4 address under **Network interface for input and
   output** when automatic routing misses the multicast network or the laptop
   has multiple adapters. That address binds both multicast receive and send.
5. Choose Find programs, select the services, set each output service ID,
   SD/HD profile, CBR/VBR mode and bitrate, then add the selected programs.
6. Edit a program from its dashboard row. Saving changes restarts the shared
   MPTS encoder briefly so the output program table remains consistent.

The output is one MPEG transport stream containing the selected programs.
FFmpeg and ffprobe are included in the folder. Python is not required.
See ARCHITECTURE.md for the full media and application workflow.

Input program discovery requires an accessible, unencrypted MPEG transport
stream that exposes its services/program table. If no programs appear, check
multicast routing, interface selection, firewall settings, and input URL.
