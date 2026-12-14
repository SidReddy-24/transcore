TransCore Windows desktop application
=====================================

Use the packaged TransCore-windows folder from the GitHub Actions artifact.
Python is not required on the Windows laptop.

1. Extract the complete folder.
2. If WebView2 Runtime is not installed, run Install-WebView2.bat once.
3. Start TransCore.exe. The dashboard opens in its own native window.
4. Enter an input MPTS URL and the output multicast IP with its starting UDP port.
5. Select Find programs, choose the services, set output service ID, type,
   CBR/VBR and bitrate, and add the selected programs.
6. Use the dashboard row actions to edit, start, stop, restart or delete a
   service. Each selected service receives its own output UDP port and SPTS.
   Check each row's Output SPTS URL for its assigned address and port.

To try the program selection flow without a customer feed:
1. Run make_test_feed.bat and leave its window open.
2. Use input udp://127.0.0.1:6001 and an available output such as
   udp://127.0.0.1:7001.
3. Click Find programs. Two test services should appear.
4. Add services; receive each SPTS at the output URL shown on its dashboard row.

If program discovery fails, check multicast routing/interface, port, firewall,
and whether the stream is encrypted. The current encoder uses CPU software
encoding. Benchmark the target Windows hardware before running many services.
