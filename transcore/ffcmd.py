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
    return build_mpts_command([ch], ffmpeg)


def build_mpts_command(channels: list[Channel], ffmpeg: str = "ffmpeg") -> list[str]:
    """Build one encoder/muxer process for services sharing an input and output.

    The mapped output stream indexes are recorded first, then grouped into
    MPEG-TS programs with ``-program``. This produces one valid MPTS rather
    than several encoders racing to write to the same UDP destination.
    """
    if not channels:
        raise ValueError("at least one channel is required")
    source = channels[0].input
    destination = channels[0].output
    if any(ch.input != source or ch.output != destination for ch in channels):
        raise ValueError("all channels in an MPTS must share one input and output")

    cmd = [
        ffmpeg, "-hide_banner", "-nostdin", "-loglevel", "warning", "-nostats",
        "-progress", "pipe:1", "-fflags", "+genpts+discardcorrupt",
        "-i", _prepare_input(source),
    ]
    maps: list[tuple[Channel, int, int | None, int, int | None]] = []
    out_stream = 0
    video_ordinal = 0
    audio_ordinal = 0
    for ch in channels:
        vid = out_stream
        vid_ordinal = video_ordinal
        video_ordinal += 1
        cmd += ["-map", f"0:{ch.video_stream_index}"]
        out_stream += 1
        aud = None
        aud_ordinal = None
        if ch.audio_stream_index is not None:
            aud = out_stream
            aud_ordinal = audio_ordinal
            audio_ordinal += 1
            cmd += ["-map", f"0:{ch.audio_stream_index}"]
            out_stream += 1
        maps.append((ch, vid, aud, vid_ordinal, aud_ordinal))

    for ch, vid, aud, vid_ordinal, aud_ordinal in maps:
        p = ch.profile
        vbps = int(p["video_kbps"]) * 1000
        hd = int(p["height"]) > 576
        level = "4" if hd else "8"
        bufsize = VBV_HIGH_LEVEL if hd else VBV_MAIN_LEVEL
        scope = f"v:{vid_ordinal}"
        cmd += [f"-c:{scope}", "mpeg2video", f"-profile:{scope}", "4",
                f"-level:{scope}", level,
                f"-filter:{scope}", ",".join((
                    (["yadif=mode=0:deint=interlaced"] if p["deinterlace"] else [])
                    + [f"scale={p['width']}:{p['height']}:flags=bicubic",
                       f"fps={p['fps']}", "setsar=1"])),
                f"-pix_fmt:{scope}", "yuv420p", f"-g:{scope}", str(p["gop"]),
                f"-bf:{scope}", str(p["bframes"]), f"-bufsize:{scope}", str(bufsize),
                f"-threads:{scope}", "1"]
        if p["rate_mode"] == "vbr":
            cmd += [f"-b:{scope}", str(vbps),
                    f"-minrate:{scope}", str(int(p["vbr_min_kbps"]) * 1000),
                    f"-maxrate:{scope}", str(int(p["vbr_max_kbps"]) * 1000)]
        else:
            cmd += [f"-b:{scope}", str(vbps), f"-minrate:{scope}", str(vbps),
                    f"-maxrate:{scope}", str(vbps)]
        if aud is not None:
            ascope = f"a:{aud_ordinal}"
            ap = p["audio_kbps"] * 1000
            if p["audio_codec"] == "copy":
                cmd += [f"-c:{ascope}", "copy"]
            else:
                cmd += [f"-c:{ascope}", p["audio_codec"], f"-b:{ascope}", str(ap),
                        f"-ar:{ascope}", str(p["audio_rate"]), f"-ac:{ascope}", "2",
                        f"-filter:{ascope}", "aresample=async=1"]

    for ch, vid, aud, _, _ in maps:
        title = re.sub(r"[:=\r\n]+", " ", ch.name).strip() or f"Program {ch.service_id}"
        args = ["-program", f"title={title}:program_num={ch.service_id}:st={vid}"]
        if aud is not None:
            args[1] += f":st={aud}"
        cmd += args

    cmd += ["-mpegts_flags", "+resend_headers", "-pcr_period", "40"]
    if all(ch.profile["rate_mode"] == "cbr" and ch.profile.get("cbr_ts") for ch in channels):
        total = sum((int(ch.profile["video_kbps"])
                     + (int(ch.profile["audio_kbps"]) if aud is not None else 0)) * 1000
                    for ch, _, aud, _, _ in maps)
        cmd += ["-muxrate", str(int(total * 1.09))]
    cmd += ["-f", "mpegts", _prepare_output(destination)]
    return cmd
