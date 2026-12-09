"""Builds the ffmpeg command line for one channel (H.264 in -> MPEG-2 TS out)."""
from __future__ import annotations

import re
from urllib.parse import urlparse

from .config import Channel

# Maximum VBV buffer sizes (bits) for MPEG-2 Main Profile.
VBV_MAIN_LEVEL = 1_835_008      # Main Level  (up to 720x576)
VBV_HIGH_LEVEL = 9_781_248      # High Level  (up to 1920x1080)


def _normalise_url(url: str) -> str:
    """Normalise URL scheme spelling before handing it to FFmpeg.

    FFmpeg protocol names are case-sensitive even though URL schemes are
    conventionally written case-insensitively. In particular, ``UDP://`` is
    treated as a filename by FFmpeg and produces "Protocol not found".
    Also accept the common accidental extra slash in multicast URLs.
    """
    url = re.sub(r"^([A-Za-z][A-Za-z0-9+.-]*):", lambda m: m.group(1).lower() + ":", url.strip())
    if url.startswith("udp:///"):
        url = "udp://" + url[len("udp:///"):]
    return url


def _prepare_input(url: str) -> str:
    """Add robust receive options for UDP inputs (large buffer, no abort on overrun)."""
    url = _normalise_url(url)
    p = urlparse(url)
    if p.scheme == "udp" and "?" not in url:
        return f"{url}?fifo_size=5000000&overrun_nonfatal=1&reuse=1"
    return url


def _prepare_output(url: str) -> str:
    url = _normalise_url(url)
    p = urlparse(url)
    if p.scheme == "udp" and "?" not in url:
        return f"{url}?pkt_size=1316"
    return url


def build_command(ch: Channel, ffmpeg: str = "ffmpeg") -> list[str]:
    p = ch.profile
    vbps = int(p["video_kbps"]) * 1000
    hd = int(p["height"]) > 576
    level = "4" if hd else "8"                       # 4 = High, 8 = Main
    bufsize = VBV_HIGH_LEVEL if hd else VBV_MAIN_LEVEL

    if p["rate_mode"] == "vbr":
        lo, hi = int(p["vbr_min_kbps"]) * 1000, int(p["vbr_max_kbps"]) * 1000
        rate_args = ["-b:v", str(vbps), "-minrate", str(lo), "-maxrate", str(hi)]
    else:
        rate_args = ["-b:v", str(vbps), "-minrate", str(vbps), "-maxrate", str(vbps)]

    filters = []
    if p["deinterlace"]:
        filters.append("yadif=mode=0:deint=interlaced")
    filters.append(f"scale={p['width']}:{p['height']}:flags=bicubic")
    filters.append(f"fps={p['fps']}")
    filters.append("setsar=1")

    cmd = [
        ffmpeg, "-hide_banner", "-nostdin", "-loglevel", "warning", "-nostats",
        "-progress", "pipe:1",
        "-fflags", "+genpts+discardcorrupt",
        "-i", _prepare_input(ch.input),
        "-map", "0:v:0", "-map", "0:a:0?",
        "-vf", ",".join(filters),
        "-c:v", "mpeg2video", "-profile:v", "4", "-level:v", level,
        *rate_args,
        "-bufsize", str(bufsize),
        "-g", str(p["gop"]), "-bf", str(p["bframes"]),
        "-pix_fmt", "yuv420p",
    ]

    acodec = p["audio_codec"]
    if acodec == "copy":
        cmd += ["-c:a", "copy"]
        abps = int(p["audio_kbps"]) * 1000
    else:
        abps = int(p["audio_kbps"]) * 1000
        cmd += ["-c:a", acodec, "-b:a", str(abps), "-ar", str(p["audio_rate"]),
                "-ac", "2", "-af", "aresample=async=1"]

    cmd += [
        "-f", "mpegts",
        "-mpegts_service_id", str(ch.service_id),
        "-mpegts_flags", "+resend_headers",
        "-pcr_period", "40",
        "-metadata", f"service_name={ch.name}",
    ]
    if ch.provider:
        cmd += ["-metadata", f"service_provider={ch.provider}"]
    if ch.pmt_pid:
        cmd += ["-mpegts_pmt_start_pid", str(ch.pmt_pid)]
    if ch.video_pid:
        cmd += ["-mpegts_start_pid", str(ch.video_pid)]
    if p["rate_mode"] == "cbr" and p["cbr_ts"]:
        # video + audio + ~9% for TS/PES overhead and PSI tables
        cmd += ["-muxrate", str(int((vbps + abps) * 1.09))]

    cmd.append(_prepare_output(ch.output))
    return cmd
