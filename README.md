# TransCore

TransCore is a Windows desktop application for converting selected services
from an incoming MPEG transport stream into separate MPEG-2 single-program
transport streams (SPTS), one output per service.

## Windows application

Download the desired Windows artifact from GitHub Actions, extract the
complete folder, install WebView2 Runtime once if it is not installed, and
launch `Start-TransCore.bat`. The dashboard is shown in a native desktop window.
Python is not required on the Windows laptop. The customer package requires a
signed license; it includes a seven-day demo and accepts customer-specific keys.

## Operator flow

1. Enter the input MPTS URL and the output multicast IP with its starting UDP port.
2. Probe the input and select the services to convert.
3. Set an output service ID, SD/HD, CBR/VBR and bitrate for each service.
4. Start the programs. TransCore assigns each service its own free UDP port,
   starting from the entered port, and launches one FFmpeg SPTS pipeline per
   service. The dashboard shows each service's exact output URL.
5. Edit or stop programs from their rows on the dashboard.

See [ARCHITECTURE.md](ARCHITECTURE.md) for the full system diagram and flow.
See [PRODUCTION_HARDWARE.md](PRODUCTION_HARDWARE.md) for the current hardware
baseline and what must pass before claiming a channel capacity.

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

Pushing to `main` builds the license-enforced customer package in GitHub
Actions. The `TransCore-windows-licensed` artifact contains the executable,
FFmpeg, ffprobe, configuration, manual, and WebView2 runtime bootstrapper. Do
not distribute internal development builds with license enforcement disabled.

## Demo and paid licensing

The licensed Windows app includes a signed seven-day trial. The timer starts on
first launch and is protected in the Windows profile and registry using DPAPI.
When the trial ends, channels stop and processing is disabled, but the desktop
window remains available so the customer can paste a paid activation key.

See [LICENSING.md](LICENSING.md) for the customer journey and the internal,
offline steps to issue a paid activation key. Paid licenses are signed, bound
to one or two PC IDs (primary and standby), and set a program limit. The default
issuer limit is 50 programs. The private signing key is never included in the
Windows package or GitHub Actions.
