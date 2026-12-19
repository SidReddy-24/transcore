"""Build FFmpeg command lines for per-service SPTS outputs."""
from __future__ import annotations

import re
from urllib.parse import urlparse, urlsplit, urlunsplit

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


def _udp_options(url: str, options: dict[str, str]) -> str:
    """Add or replace UDP URL options without dropping caller-supplied options."""
    url = _normalise_url(url)
    p = urlparse(url)
    if p.scheme != "udp":
        return url
    base, _, query = url.partition("?")
    parts = [part for part in query.split("&") if part]
    for key, value in options.items():
        found = False
        updated = []
        for part in parts:
            if part.split("=", 1)[0] == key:
                if not found:
                    updated.append(f"{key}={value}")
                    found = True
            else:
                updated.append(part)
        if not found:
            updated.append(f"{key}={value}")
        parts = updated
    return base + ("?" + "&".join(parts) if parts else "")


def _prepare_input(url: str, local_address: str = "") -> str:
    """Join multicast with a bounded queue (fifo_size is 188-byte TS packets)."""
    # A 5,000,000-packet FIFO is about 0.88 GiB for every FFmpeg process/channel.
    # Keep a little above FFmpeg's 28,672-packet default to absorb short bursts.
    options = {"fifo_size": "32768", "overrun_nonfatal": "1", "reuse": "1"}
    if local_address:
        options["localaddr"] = local_address
    return _udp_options(url, options)


def _prepare_output(url: str, local_address: str = "") -> str:
    url = _normalise_url(url)
    # FFmpeg's @ prefix means "join this group" on receive; output destinations
    # must name the multicast group directly.
    if url.startswith("udp://@"):
        url = "udp://" + url[len("udp://@"):]
    options = {"pkt_size": "1316"}
    if local_address:
        options["localaddr"] = local_address
    return _udp_options(url, options)


def udp_url_with_port(url: str, port: int) -> str:
    """Return a UDP destination URL using the same address and a new port."""
    url = _normalise_url(url)
    if url.startswith("udp://@"):
        url = "udp://" + url[len("udp://@"):]
    parsed = urlsplit(url)
    if parsed.scheme != "udp" or not parsed.hostname:
        raise ValueError("SPTS output must be a UDP URL with a multicast IP address")
    try:
        if parsed.port is None:
            raise ValueError("SPTS output URL must include a UDP port")
    except ValueError as exc:
        raise ValueError("SPTS output URL must include a valid UDP port") from exc
    if not 1 <= int(port) <= 65535:
        raise ValueError("SPTS UDP port must be between 1 and 65535")
    host = parsed.hostname
    if ":" in host:
        host = f"[{host}]"
    return urlunsplit((parsed.scheme, f"{host}:{int(port)}", parsed.path,
                       parsed.query, parsed.fragment))


def build_spts_command(ch: Channel, ffmpeg: str = "ffmpeg") -> list[str]:
    """Build one FFmpeg command that emits only the selected input service."""

    cmd = [
        ffmpeg, "-hide_banner", "-nostdin", "-loglevel", "warning", "-nostats",
        "-progress", "pipe:1", "-fflags", "+genpts", "-err_detect", "ignore_err",
        "-i", _prepare_input(ch.input, ch.input_local_address),
    ]
    # Select audio and video from this input program only, preventing an
    # elementary stream from another service from entering this SPTS.
    if ch.program_id is not None:
        video_map = f"0:p:{ch.program_id}:v:0"
        audio_map = f"0:p:{ch.program_id}:a:0"
    else:
        video_map = f"0:{ch.video_stream_index}"
        audio_map = (f"0:{ch.audio_stream_index}"
                     if ch.audio_stream_index is not None else None)
    cmd += ["-map", video_map]
    if ch.audio_stream_index is not None:
        cmd += ["-map", audio_map or f"0:{ch.audio_stream_index}"]

    p = ch.profile
    vbps = int(p["video_kbps"]) * 1000
    hd = int(p["height"]) > 576
    level = "4" if hd else "8"
    bufsize = VBV_HIGH_LEVEL if hd else VBV_MAIN_LEVEL
    vscope = "v:0"
    cmd += [f"-c:{vscope}", "mpeg2video", f"-profile:{vscope}", "4",
            f"-level:{vscope}", level,
            f"-filter:{vscope}", ",".join((
                (["yadif=mode=0:deint=interlaced"] if p["deinterlace"] else [])
                + [f"scale={p['width']}:{p['height']}:flags=bicubic",
                   f"fps={p['fps']}", "setsar=1"])),
            f"-pix_fmt:{vscope}", "yuv420p", f"-g:{vscope}", str(p["gop"]),
            f"-bf:{vscope}", str(p["bframes"]), f"-bufsize:{vscope}", str(bufsize),
            f"-threads:{vscope}", "1"]
    if p["rate_mode"] == "vbr":
        cmd += [f"-b:{vscope}", str(vbps),
                f"-minrate:{vscope}", str(int(p["vbr_min_kbps"]) * 1000),
                f"-maxrate:{vscope}", str(int(p["vbr_max_kbps"]) * 1000)]
    else:
        cmd += [f"-b:{vscope}", str(vbps), f"-minrate:{vscope}", str(vbps),
                f"-maxrate:{vscope}", str(vbps)]
    if ch.audio_stream_index is not None:
        ascope = "a:0"
        ap = p["audio_kbps"] * 1000
        # Always normalize service audio for MPEG-2 transport output. MP2 at
        # 48 kHz stereo is broadly supported by set-top boxes, including when
        # the source audio is AAC, AC-3, or multichannel.
        cmd += [f"-c:{ascope}", p["audio_codec"], f"-b:{ascope}", str(ap),
                f"-ar:{ascope}", str(p["audio_rate"]), f"-ac:{ascope}", "2",
                # Fill/trim small PTS gaps and keep audio aligned with output PTS.
                f"-filter:{ascope}", "aresample=async=1000:first_pts=0"]

    title = re.sub(r"[:=\r\n]+", " ", ch.name).strip() or f"Program {ch.service_id}"
    program = f"title={title}:program_num={ch.service_id}:st=0"
    if ch.audio_stream_index is not None:
        program += ":st=1"
    cmd += ["-program", program]

    cmd += ["-mpegts_flags", "+resend_headers", "-pcr_period", "40"]
    if p["rate_mode"] == "cbr" and p.get("cbr_ts"):
        total = (int(p["video_kbps"])
                 + (int(p["audio_kbps"]) if ch.audio_stream_index is not None else 0)) * 1000
        cmd += ["-muxrate", str(int(total * 1.09))]
    cmd += ["-f", "mpegts", _prepare_output(ch.output, ch.output_local_address)]
    return cmd
