TransCore Windows desktop app
============================

1. Extract the complete TransCore folder. If Windows offers an "Unblock" option
   in the downloaded ZIP's Properties, select it before extracting.
2. If the laptop does not already have Microsoft Edge WebView2 Runtime, run
   Install-WebView2.bat once. Internet access is required for installation.
3. Double-click Start-TransCore.bat to launch the app. Keep the command window open
   while TransCore is running; it will display the exit code if the app closes.
   The launcher clears Windows' download block from bundled runtime files. The
   included demo license starts its 7-day timer on first launch and is tied to
   this Windows installation. The remaining demo time and PC ID appear in the app.
   The dashboard opens as a native desktop window, not in an external browser.
   Startup errors are logged to `%LOCALAPPDATA%\TransCore\logs\startup.log`.
   Keep the app open while channels run.
4. Enter the input multicast/MPTS URL and the output multicast IP with its starting UDP port.
   Select the Ethernet IPv4 address for **Input network interface** and
   **Output network interface** independently. Choose the card connected to
   each network, or leave either set to Automatic for Windows routing.
5. Choose Find programs, select the services, set each output service ID,
   SD/HD profile, CBR/VBR mode and bitrate, then add the selected programs.
6. TransCore assigns one distinct UDP port to every selected service, starting
   at the port entered above. The dashboard shows each service's full SPTS URL.
   For example, base port 5000 assigns 5000, 5001, 5002, and so on, skipping
   ports already used by TransCore.
7. Edit a program from its dashboard row. Saving changes restarts only that
   service's SPTS encoder briefly.

Each output URL carries one MPEG transport stream program (SPTS). Receivers
should join the multicast group and the service's assigned UDP port.
FFmpeg and ffprobe are included in the folder. Python is not required.
See ARCHITECTURE.md for the full media and application workflow.

Input program discovery requires an accessible, unencrypted MPEG transport
stream that exposes its services/program table. If no programs appear, check
multicast routing, interface selection, firewall settings, and input URL.

TransCore converts selected audio to stereo 48 kHz MP2 for MPEG-2 output.
If FFmpeg logs repeated corrupt MPEG-TS/PES packets while audio breaks up, the
input feed or LAN is losing/corrupting packets; the encoder cannot reconstruct
missing source audio. Verify the incoming stream and multicast network path.


Demo and paid licensing
-----------------------
The demo works for 7 days from first launch. TransCore stores its activation
record in the Windows user profile and registry, protected with Windows DPAPI,
so restarting the app does not restart the trial. The computer clock must not
be moved backwards. After expiry, encoding controls are disabled and running
channels are stopped; the app stays open so you can activate a purchase. Ask the
vendor for a signed activation key, paste it in the **Activate TransCore**
section of the dashboard, and click **Activate**. No restart or license-file
replacement is needed. For a primary/standby pair, activate both servers with
the same key. It is bound to the PC IDs shown in TransCore. Licensing steps for
the vendor are documented in LICENSING.md.
