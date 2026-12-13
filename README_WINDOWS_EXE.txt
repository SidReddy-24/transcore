TransCore Windows desktop app
============================

1. Extract the complete TransCore folder. If Windows offers an "Unblock" option
   in the downloaded ZIP's Properties, select it before extracting.
2. If the laptop does not already have Microsoft Edge WebView2 Runtime, run
   Install-WebView2.bat once. Internet access is required for installation.
3. Double-click Start-TransCore.bat to launch the app. Keep the command window open
   while TransCore is running; it will display the exit code if the app closes.
   The launcher clears Windows' download block from bundled runtime files. The
   included demo license starts its 72-hour timer on first launch and is tied to
   this Windows installation. The remaining demo time and PC ID appear in the app.
   Keep the original TransCore.license file beside TransCore.exe; do not delete it.
   The dashboard opens as a native desktop window, not in an external browser.
   Startup errors are logged to `%LOCALAPPDATA%\TransCore\logs\startup.log`.
   Keep the app open while channels run.
4. Enter the input multicast/MPTS URL and the combined output multicast URL.
   Select the Ethernet IPv4 address for **Input network interface** and
   **Output network interface** independently. Choose the card connected to
   each network, or leave either set to Automatic for Windows routing.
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


Demo and paid licensing
-----------------------
The demo works for 72 hours from first launch. TransCore stores its activation
record in the Windows user profile and registry, protected with Windows DPAPI,
so restarting the app does not restart the trial. The computer clock must not
be moved backwards. After expiry, encoding controls are disabled and running
channels are stopped. To activate a purchase, obtain a paid TransCore.license
file from the vendor, replace the demo file beside TransCore.exe, and restart.
Paid licenses are bound to the PC ID shown in the app. For a machine change,
request a reissued license.
