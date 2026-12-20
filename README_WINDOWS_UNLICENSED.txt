TransCore internal development setup — NOT FOR CLIENTS
======================================================

1. Extract `TransCore-windows-dev-unlicensed.zip`.
2. Double-click `TransCore-Development-Setup.exe`. It installs into your
   Windows user profile and creates a Start menu shortcut. Admin permission is
   not required. It checks for WebView2 Runtime and installs it if needed.
3. Launch TransCore Development from the Start menu. Activation is disabled in
   this build so you can test channel setup and conversion without a key.

This build has no expiry and no license enforcement. Never share it with a
client. Use the licensed customer setup for demos and paid deployments.
Startup errors are logged to `%LOCALAPPDATA%\TransCore\logs\startup.log`.
