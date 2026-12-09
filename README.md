# TransCore v0.1

Live H.264 (MPEG-4) to MPEG-2 transcoding supervisor. It runs one FFmpeg process per
channel, keeps each one alive, and shows status on a web dashboard.

## Requirements
- Linux (Ubuntu 22.04/24.04 LTS recommended)
- Python 3.10+, FFmpeg 6+ (`sudo apt install ffmpeg python3-pip`)
- `pip install -r requirements.txt`

## Run
    python3 -m transcore -c channels.example.yaml --check    # validate config
    python3 -m transcore -c channels.yaml                    # start; dashboard on port 8080

Set `TRANSCORE_TOKEN=secret` to require a token for start/stop/restart calls.
Keep the dashboard on a private management network.

## What it does
- H.264 in (UDP, multicast, SRT, RTMP, HLS, RTSP) -> MPEG-2 CBR MPEG-TS out (UDP/multicast)
- SD and HD profiles, per-channel overrides, HD to SD scaling, deinterlacing
- Rate mode per channel: `rate_mode: cbr` (fixed) or `vbr` (moves between `vbr_min_kbps` and `vbr_max_kbps`); SD video bitrate limited to 1500-4000 kbps
- MP2 or AC-3 audio (or copy), service ID, service name, PIDs, constant-rate transport stream
- Auto-restart with back-off, stall detection (input lost), live bitrate/fps/uptime
- Web dashboard and JSON API: `/api/status`, `/api/channels/<id>/{start,stop,restart,log}`, `/api/all/{start,stop}`

## Test
    bash tests/run_demo.sh      # fake H.264 feeds -> TransCore -> verify output with ffprobe

## Not built yet
Active/standby failover, email/SMS alerts, black/frozen/silence detection, licence key,
bulk import from spreadsheet, systemd unit, Windows support.

## Failover (active/standby)
Two servers run TransCore with the same channel list; add an `ha:` section to each
(see channels.example.yaml). The primary is on air; the backup watches it and takes over
within about `fail_after` seconds if it stops answering or has nothing on air. A restarted
primary stays standby (no duplicate output); use "Take over now" on the dashboard to switch back.
Limits: the channel list is not synced between servers yet; the outputs must be the same
address on both; a hard crash of the TransCore process can leave its ffmpeg running until restart.
