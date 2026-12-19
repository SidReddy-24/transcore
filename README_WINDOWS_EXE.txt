TransCore Windows desktop app
============================

1. Ask IT to copy the complete TransCore folder under `C:\Program Files\TransCore`.
   Running from Downloads/Desktop is blocked because those folders are writable
   by standard users. If Windows offers an "Unblock" option
   in the downloaded ZIP's Properties, select it before extracting.
2. If the laptop does not already have Microsoft Edge WebView2 Runtime, run the
   included `WebView2Setup.exe` installer. Internet access is required to download
   the runtime. TransCore itself launches directly from `TransCore.exe`.
3. Double-click `TransCore.exe`. Before activation, the dashboard displays the
   PC ID. Send that ID to TransCore to receive a signed demo or paid activation key.
   Paste the key under **Activate TransCore**. Demo expiry is fixed in the signed
   key at issuance; reinstalling the app will not restart the demo.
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
Demo duration is set by the issuer when creating a PC-bound key. TransCore
verifies the signature, PC ID, and fixed expiry locally; no Internet connection
is needed. Deleting or reinstalling the application folder does not restart
the signed expiry. After expiry, encoding controls are disabled and running
channels are stopped; the app stays open so you can activate a purchase. Ask the
vendor for a signed activation key, paste it in the **Activate TransCore**
section of the dashboard, and click **Activate**. No restart or license-file
replacement is needed. For a primary/standby pair, activate both servers with
the same key. It is bound to the PC IDs shown in TransCore. Licensing steps for
the vendor are documented in LICENSING.md.
