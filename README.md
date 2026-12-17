# TransCore

TransCore is a Windows desktop application for converting selected services
from an incoming MPEG transport stream into separate MPEG-2 single-program
transport streams (SPTS), one output per service.

## Windows application

Download the desired Windows artifact from GitHub Actions, extract the
complete folder, install WebView2 Runtime once if it is not installed, and
launch `Start-TransCore.bat`. The dashboard is shown in a native desktop window.
Python is not required on the Windows laptop. The unlicensed package has no
expiry; use the licensed demo package for a 7-day trial or paid activation.
See the README in the package you choose.

## Operator flow

1. Enter the input MPTS URL and the output multicast IP with its starting UDP port.
2. Probe the input and select the services to convert.
3. Set an output service ID, SD/HD, CBR/VBR and bitrate for each service.
4. Start the programs. TransCore assigns each service its own free UDP port,
   starting from the entered port, and launches one FFmpeg SPTS pipeline per
   service. The dashboard shows each service's exact output URL.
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

Pushing to `main` builds two Windows folders in GitHub Actions. The
`TransCore-windows-unlicensed` artifact runs without license enforcement or an
expiry; adding a paid license file cannot enable checks in this build. For a
paid deployment, use the separate `TransCore-windows-licensed-demo` artifact,
which enforces the 7-day demo and paid-license verification. Both
contain the executable, FFmpeg, ffprobe, configuration, manual, and WebView2
runtime bootstrapper.

## Demo and paid licensing

The packaged Windows app includes a signed demo license with a 7-day trial. Its clock starts on the first app launch and persists across restarts in the Windows profile and registry using DPAPI. Expiry disables encoding actions and stops channels; the app files are not deleted. The dashboard displays remaining time and the PC ID. After purchase, replace `TransCore.license` beside `TransCore.exe` with the machine-bound paid license and restart the app.

Paid license signing is an issuer-only operation. Keep `.private/TransCore-license-private.pem` offline and out of GitHub releases. Install project requirements on the issuer computer, then run `python tools/issue_license.py paid --machine-id <PC-ID> --output TransCore.license`. Add `--expires-on YYYY-MM-DD` for a dated license. The customer shares only the PC ID visible in TransCore and receives the generated license file. The public verification key is bundled in the app; the private signing key is never packaged.
