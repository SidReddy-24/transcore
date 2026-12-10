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
    """Join UDP multicast on the selected interface and set safe receive buffers."""
    options = {"fifo_size": "5000000", "overrun_nonfatal": "1", "reuse": "1"}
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
    input_local_address = channels[0].input_local_address
    output_local_address = channels[0].output_local_address
    if any(ch.input != source or ch.output != destination
           or ch.input_local_address != input_local_address
           or ch.output_local_address != output_local_address for ch in channels):
        raise ValueError("all channels in an MPTS must share input, output, and their network interfaces")

    cmd = [
        ffmpeg, "-hide_banner", "-nostdin", "-loglevel", "warning", "-nostats",
        "-progress", "pipe:1", "-fflags", "+genpts+discardcorrupt",
        "-i", _prepare_input(source, input_local_address),
    ]
    maps: list[tuple[Channel, int, int | None, int, int | None]] = []
    out_stream = 0
    video_ordinal = 0
    audio_ordinal = 0
    # Keep output stream/PID assignment stable across process restarts. The
    # active set is unordered, so callers may pass channels in arbitrary order.
    for ch in sorted(channels, key=lambda item: (item.service_id, item.id)):
        vid = out_stream
        vid_ordinal = video_ordinal
        video_ordinal += 1
        # Program-scoped selectors keep audio and video bound to the chosen
        # input service. Retain global indexes only for legacy configs that
        # do not have an input program ID.
        if ch.program_id is not None:
            video_map = f"0:p:{ch.program_id}:v:0"
            audio_map = f"0:p:{ch.program_id}:a:0"
        else:
            video_map = f"0:{ch.video_stream_index}"
            audio_map = (f"0:{ch.audio_stream_index}"
                         if ch.audio_stream_index is not None else None)
        cmd += ["-map", video_map]
        out_stream += 1
        aud = None
        aud_ordinal = None
        if ch.audio_stream_index is not None:
            aud = out_stream
            aud_ordinal = audio_ordinal
            audio_ordinal += 1
            cmd += ["-map", audio_map or f"0:{ch.audio_stream_index}"]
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
                        # Let audio follow the source timestamps through the
                        # video fps/deinterlace filters. async=1 only permits
                        # one sample/second of correction, which is too small
                        # to correct ordinary transport-stream clock jitter.
                        f"-filter:{ascope}", "aresample=async=1000"]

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
    cmd += ["-f", "mpegts", _prepare_output(destination, output_local_address)]
    return cmd
