TransCore unlicensed customer build
===================================

This customer build runs without a demo or paid license check and has no expiry.
It will continue to run without a license. When the customer purchases, provide
the separate licensed TransCore package and a paid license file issued for that
PC. Copying a license file beside this unlicensed executable does not enable
license enforcement; use the licensed package for paid deployments.

Extract the complete folder and double-click Start-TransCore.bat. Keep the
launcher window open while the app runs. If Windows reports
a Python.Runtime.dll or Python.NET startup error, use Start-TransCore.bat.
If the laptop does not have Microsoft Edge WebView2 Runtime, run
Install-WebView2.bat once.

Select input and output network interfaces independently in the Add input
window. Enter the output multicast IP and starting UDP port; TransCore assigns
one distinct port per selected service and displays each SPTS output URL. This
build includes FFmpeg, ffprobe and the application manual. Startup errors are
logged to `%LOCALAPPDATA%\TransCore\logs\startup.log`.
