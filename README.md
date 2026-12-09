# TransCore

TransCore is a Windows desktop application for converting selected services
from one incoming MPEG transport stream into a single outgoing MPEG-2
multi-program transport stream (MPTS).

## Windows application

Download the `TransCore-windows` artifact from GitHub Actions, extract the
complete folder, install WebView2 Runtime once if it is not installed, and
launch `TransCore.exe`. The dashboard is shown in a native desktop window.
Python is not required on the Windows laptop. See `README_WINDOWS_EXE.txt`.

## Operator flow

1. Enter the input MPTS URL and one combined output URL.
2. Probe the input and select the services to convert.
3. Set an output service ID, SD/HD, CBR/VBR and bitrate for each service.
4. Start the programs. TransCore launches one FFmpeg encode/mux pipeline for
   the input/output pair and places all selected services in the same output.
5. Edit or stop programs from their rows on the dashboard.

See [ARCHITECTURE.md](ARCHITECTURE.md) for the full system diagram and flow.

## Local development

Python 3.10+ and FFmpeg/ffprobe are required. Install the packages with
`pip install -r requirements.txt`, then run:

```text
python -m transcore -c channels.yaml
```

In source mode, the Flask dashboard is served locally at `127.0.0.1:8080`.
The packaged Windows executable hosts that dashboard inside a desktop window.

## Network and capacity

Program discovery needs an accessible, unencrypted transport stream with
program tables. Confirm multicast routing, network interface, and firewall
rules when probing returns no programs. Video is encoded using FFmpeg's
software MPEG-2 encoder. Measure CPU load and real-time speed with the target
channel mix before planning 40-50 services; the application does not claim
that channel capacity without a hardware benchmark.

## GitHub build

Pushing to `main` builds the Windows folder in GitHub Actions and uploads a
`TransCore-windows` artifact. The artifact contains the executable, FFmpeg,
ffprobe, configuration, manual, and WebView2 runtime bootstrapper.
