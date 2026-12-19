# TransCore

TransCore is a Windows desktop application for converting selected services
from an incoming MPEG transport stream into separate MPEG-2 single-program
transport streams (SPTS), one output per service.

## Windows application

Download `TransCore-windows-licensed.zip` from the `TransCore-Windows-Builds`
GitHub Actions artifact and have the client's IT administrator install the
complete folder under `C:\Program Files\TransCore`.
Install WebView2 Runtime once if needed, then launch `TransCore.exe`. The app
opens in a native desktop window; Python is not needed on the client PC. The
package has no generic demo key. Issue a PC-bound demo or paid key offline and
have the client paste it into the dashboard.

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

Pushing to `main` builds both Windows packages in one GitHub Actions run. The
single `TransCore-Windows-Builds` artifact contains separate licensed and
unlicensed ZIP files, each with the executable, FFmpeg, ffprobe, configuration,
manual, and WebView2 runtime bootstrapper. Do not distribute the internal
development ZIP to clients.

The same Actions run also includes `TransCore-windows-dev-unlicensed.zip` for
internal testing. It skips activation and must never be given to a client. The
development build can run from an extracted folder; the licensed customer build
requires installation under Program Files.

## Demo and paid licensing

The app displays a PC ID before activation. Signed demo keys contain an
absolute expiry date, so deleting or reinstalling the app does not restart the
demo. DPAPI-protected local state also detects ordinary clock rollback. After
expiry, channels stop and the activation screen remains available.

See [LICENSING.md](LICENSING.md) for the customer journey and offline key
issuance. Licenses are signed, bound
to one or two PC IDs (primary and standby), and set a program limit. The default
issuer limit is 50 programs. The private signing key is never included in the
Windows package or GitHub Actions.
