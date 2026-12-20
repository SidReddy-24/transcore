TransCore licensed customer setup
=================================

1. Extract `TransCore-windows-licensed.zip`.
2. Double-click `TransCore-Client-Setup.exe`. The installer requests IT/admin
   permission and installs TransCore under `C:\Program Files\TransCore`.
   It puts the app files in place, checks for Microsoft Edge WebView2 Runtime,
   and installs the runtime if needed. No manual folder copy is required.
3. Leave “Launch TransCore” selected at the end. The app opens to the activation
   screen and displays this computer's PC ID. Send the ID to TransCore to get a
   signed demo or paid key. Paste the key into the app to activate.
4. Later, start TransCore from the Start menu shortcut. Its files remain in the
   protected Program Files folder. Python is not required.

If your company blocks installation, ask IT to approve or run the setup.
TransCore cannot be installed into Program Files by a standard user without
that permission. Startup errors are logged to
`%LOCALAPPDATA%\TransCore\logs\startup.log`.

After activation, enter the input MPTS/multicast URL and the output multicast
IP with its starting UDP port. Choose input and output network interfaces
independently. Select services, set the output service IDs and encoding, then
start them. TransCore assigns a distinct UDP port to each selected SPTS output.

For audio or input errors, inspect the selected service logs and verify that
the source transport stream and LAN path are not dropping/corrupting packets.
