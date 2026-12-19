TransCore internal development build — NOT FOR CLIENTS
=====================================================

This internal build has licensing disabled. It is for development and testing
only. It has no expiry or activation screen and must never be given to a client.

Extract the complete folder and launch `TransCore.exe`. No Python installation
is needed. If Microsoft Edge WebView2 Runtime is missing, run the included
`WebView2Setup.exe` installer once.

Select input and output network interfaces independently in the Add input
window. Enter the output multicast IP and starting UDP port; TransCore assigns
one distinct port per selected service and displays each SPTS output URL. This
build includes FFmpeg, ffprobe and the application manual. Startup errors are
logged to `%LOCALAPPDATA%\TransCore\logs\startup.log`.

Use the separate `TransCore-windows-licensed` artifact for customer delivery.
