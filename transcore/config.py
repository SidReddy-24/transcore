"""Configuration loading, validation and saving for TransCore."""
from __future__ import annotations

import copy
import ipaddress
import os
import shutil
import sys
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

import yaml

if getattr(sys, "frozen", False):          # running as TransCore.exe
    APP_DIR = Path(sys.executable).resolve().parent
else:
    APP_DIR = Path(__file__).resolve().parent.parent

SD_MIN_KBPS = 1500
SD_MAX_KBPS = 4000

DEFAULT_PROFILE = {
    "width": 720,
    "height": 576,
    "fps": 25,
    "video_kbps": 3500,
    "rate_mode": "cbr",         # cbr | vbr
    "vbr_min_kbps": None,       # VBR floor; default SD 1500, HD 0.6 x video_kbps
    "vbr_max_kbps": None,       # VBR ceiling; default SD 4000, HD 1.4 x video_kbps
    "audio_codec": "mp2",       # output is normalized to MP2 for MPEG-2 SPTS
    "audio_kbps": 192,
    "audio_rate": 48000,
    "gop": 12,
    "bframes": 2,
    "deinterlace": True,
    "cbr_ts": True,             # CBR only: pad the transport stream to a constant rate
}

BUILTIN_PROFILES = {
    "sd": {"width": 720, "height": 576, "video_kbps": 3500, "audio_kbps": 192},
    "hd": {"width": 1920, "height": 1080, "video_kbps": 13000, "audio_kbps": 256},
}

DEFAULT_RESTART = {
    "stall_seconds": 8,         # no encoder progress for this long -> restart
    "backoff_min": 2,
    "backoff_max": 30,
    "healthy_after": 20,        # seconds of clean run before backoff resets
}


class ConfigError(ValueError):
    pass


def normalize_local_address(value: Any) -> str:
    """Validate the optional IPv4 address used to bind UDP multicast I/O."""
    if value in (None, ""):
        return ""
    try:
        return str(ipaddress.IPv4Address(str(value).strip()))
    except ipaddress.AddressValueError as exc:
        raise ConfigError(f"local network interface must be an IPv4 address (got {value!r})") from exc


@dataclass
class Channel:
    id: str
    name: str
    input: str
    output: str
    profile: dict[str, Any]
    service_id: int
    input_local_address: str = ""
    output_local_address: str = ""
    program_id: int | None = None
    video_stream_index: int = 0
    audio_stream_index: int | None = 1
    autostart: bool = True
    video_pid: int | None = None
    audio_pid: int | None = None
    pmt_pid: int | None = None
    provider: str = ""
    raw: dict[str, Any] = field(default_factory=dict)   # as written in the config file


@dataclass
class Config:
    host: str = "127.0.0.1"
    port: int = 8080
    ffmpeg: str = "ffmpeg"
    restart: dict[str, Any] = field(default_factory=lambda: dict(DEFAULT_RESTART))
    profiles: dict[str, Any] = field(default_factory=dict)
    channels: list[Channel] = field(default_factory=list)
    path: Path | None = None
    ha: dict[str, Any] = field(default_factory=dict)
    extra: dict[str, Any] = field(default_factory=dict)  # other top-level keys, kept on save


def find_ffmpeg(configured: str) -> str:
    """Use the configured path; otherwise look next to the app (Windows bundle), then PATH."""
    if configured and configured != "ffmpeg":
        p = Path(configured)
        return str(p if p.is_absolute() else (APP_DIR / p))
    exe = "ffmpeg.exe" if sys.platform == "win32" else "ffmpeg"
    for cand in (APP_DIR / "ffmpeg" / "bin" / exe, APP_DIR / "ffmpeg" / exe, APP_DIR / exe):
        if cand.exists():
            return str(cand)
    return shutil.which("ffmpeg") or "ffmpeg"


def parse_channel(ch: dict[str, Any], index: int, profiles: dict[str, Any],
                  used_ids: set[str], used_outputs: set[str], used_sids: set[int]) -> Channel:
    """Validate one channel entry and return a Channel. Raises ConfigError."""
    for key in ("id", "input", "output"):
        if not str(ch.get(key, "")).strip():
            raise ConfigError(f"channel #{index}: missing '{key}'")
    cid = str(ch["id"]).strip()
    if cid in used_ids:
        raise ConfigError(f"duplicate channel id '{cid}'")
    # The supervisor migrates legacy shared MPTS URLs to one SPTS port/service.

    base = copy.deepcopy(DEFAULT_PROFILE)
    pname = ch.get("profile")
    if pname:
        if pname not in profiles:
            raise ConfigError(f"channel '{cid}': unknown profile '{pname}'")
        base.update(profiles[pname])
    base.update(ch.get("overrides", {}))

    base["rate_mode"] = str(base["rate_mode"]).lower()
    if base["rate_mode"] not in ("cbr", "vbr"):
        raise ConfigError(f"channel '{cid}': rate_mode must be cbr or vbr")
    kbps = int(base["video_kbps"])
    sd = int(base["height"]) <= 576
    if sd:
        if not SD_MIN_KBPS <= kbps <= SD_MAX_KBPS:
            raise ConfigError(
                f"channel '{cid}': SD video_kbps must be {SD_MIN_KBPS}-{SD_MAX_KBPS} (got {kbps})")
    elif not 500 <= kbps <= 40000:
        raise ConfigError(f"channel '{cid}': video_kbps out of range")

    if base["rate_mode"] == "vbr":
        if base["vbr_min_kbps"] is None:
            base["vbr_min_kbps"] = SD_MIN_KBPS if sd else int(kbps * 0.6)
        if base["vbr_max_kbps"] is None:
            base["vbr_max_kbps"] = SD_MAX_KBPS if sd else int(kbps * 1.4)
        lo, hi = int(base["vbr_min_kbps"]), int(base["vbr_max_kbps"])
        if not lo <= kbps <= hi:
            raise ConfigError(
                f"channel '{cid}': VBR needs min <= video_kbps <= max (got {lo} / {kbps} / {hi})")
        if sd and (lo < SD_MIN_KBPS or hi > SD_MAX_KBPS):
            raise ConfigError(
                f"channel '{cid}': SD VBR range must stay within {SD_MIN_KBPS}-{SD_MAX_KBPS}")
    if base["audio_codec"] not in ("mp2", "ac3", "copy"):
        raise ConfigError(f"channel '{cid}': audio_codec must be mp2, ac3 or copy")
    # TransCore emits MPEG-2 SPTS with normalized MP2 audio. Legacy `copy` and
    # AC-3 settings are migrated so non-MP2 source audio is never passed through.
    base["audio_codec"] = "mp2"
    base["audio_rate"] = 48000

    sid = int(ch.get("service_id", 1000 + index))
    if not 1 <= sid <= 65535:
        raise ConfigError(f"channel '{cid}': service_id must be between 1 and 65535")
    if sid in used_sids:
        raise ConfigError(f"channel '{cid}': service_id {sid} is already used")

    return Channel(
        id=cid, name=ch.get("name", cid), input=ch["input"], output=ch["output"],
        profile=base, service_id=sid,
        input_local_address=normalize_local_address(
            ch.get("input_local_address", ch.get("local_address"))),
        output_local_address=normalize_local_address(
            ch.get("output_local_address", ch.get("local_address"))),
        autostart=bool(ch.get("autostart", True)),
        video_pid=ch.get("video_pid"), audio_pid=ch.get("audio_pid"),
        pmt_pid=ch.get("pmt_pid"), provider=ch.get("provider", ""), raw=dict(ch),
        program_id=int(ch["program_id"]) if ch.get("program_id") is not None else None,
        video_stream_index=int(ch.get("video_stream_index", 0)),
        audio_stream_index=(int(ch.get("audio_stream_index", 1))
                            if ch.get("audio_stream_index", 1) is not None else None),
    )


def load_config(path: str | Path) -> Config:
    path = Path(path)
    raw = yaml.safe_load(path.read_text(encoding="utf-8")) or {}
    server = raw.get("server", {})
    profiles = {**BUILTIN_PROFILES, **raw.get("profiles", {})}
    cfg = Config(
        host=server.get("host", "127.0.0.1"),
        port=int(server.get("port", 8080)),
        ffmpeg=find_ffmpeg(raw.get("ffmpeg", "ffmpeg")),
        restart={**DEFAULT_RESTART, **raw.get("restart", {})},
        profiles=profiles,
        ha=raw.get("ha") or {},
        path=path,
        extra={k: v for k, v in raw.items() if k != "channels"},
    )
    ids: set[str] = set()
    outs: set[str] = set()
    sids: set[int] = set()
    for i, ch in enumerate(raw.get("channels") or [], start=1):
        c = parse_channel(ch, i, profiles, ids, outs, sids)
        ids.add(c.id); outs.add(c.output); sids.add(c.service_id)
        cfg.channels.append(c)
    return cfg


def save_config(cfg: Config) -> None:
    """Write the channel list back to the config file (a .bak copy is kept)."""
    if not cfg.path:
        return
    data = dict(cfg.extra)
    data["channels"] = [c.raw for c in cfg.channels]
    if cfg.path.exists():
        shutil.copyfile(cfg.path, str(cfg.path) + ".bak")
    tmp = str(cfg.path) + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        yaml.safe_dump(data, f, sort_keys=False, allow_unicode=True)
    os.replace(tmp, cfg.path)
