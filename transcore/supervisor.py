"""Supervise one FFmpeg process for each input service and SPTS output."""
from __future__ import annotations

import subprocess
import sys
import threading
import time
from collections import deque
from typing import Any
from urllib.parse import urlsplit

from .config import Channel, Config, ConfigError, parse_channel, save_config
from .ffcmd import _normalise_url, build_spts_command, udp_url_with_port

STATES = ("stopped", "starting", "running", "stalled", "restarting", "failed")


class MuxWorker:
    """A channel encoder/muxer that writes one SPTS endpoint."""
    def __init__(self, channels: list[Channel], cfg: Config):
        if len(channels) != 1:
            raise ValueError("each TransCore worker must contain exactly one SPTS service")
        self.channels = {ch.id: ch for ch in channels}
        self.cfg = cfg
        self.lock = threading.RLock()
        self.active: set[str] = {ch.id for ch in channels if ch.autostart}
        self.state = "stopped"
        self.proc: subprocess.Popen | None = None
        self.thread: threading.Thread | None = None
        self.stop_evt = threading.Event()
        self.log: deque[str] = deque(maxlen=250)
        self.restarts = 0
        self.started_at: float | None = None
        self.last_progress: float | None = None
        self.metrics: dict[str, Any] = {}
        self.last_error = ""

    @property
    def want_running(self) -> bool:
        return bool(self.active)

    @property
    def ch(self) -> Channel:
        return next(iter(self.channels.values()))

    def _launch(self) -> None:
        if not (self.thread and self.thread.is_alive()):
            self.stop_evt.clear()
            self.thread = threading.Thread(target=self._run, name="mpts-mux", daemon=True)
            self.thread.start()

    def set_active(self, cid: str, on: bool) -> None:
        with self.lock:
            if on:
                self.active.add(cid)
                self._launch()
            else:
                self.active.discard(cid)
                if self.active:
                    self._kill()  # restart once to apply the new selected program set
                else:
                    self._kill()

    def start(self) -> None:
        self.start_channels(self.channels)

    def start_channels(self, channel_ids: Any) -> None:
        with self.lock:
            self.active.update(channel_ids)
            self._launch()

    def stop(self, wait: bool = False) -> None:
        with self.lock:
            self.active.clear()
            self.stop_evt.set()
            self._kill()
        if wait and self.thread:
            self.thread.join(timeout=10)
        self.state = "stopped"
        self.metrics = {}

    def restart(self) -> None:
        self._log("manual restart requested")
        self._kill()

    def replace_channels(self, channels: list[Channel]) -> None:
        with self.lock:
            old_active = self.active.copy()
            self.channels = {ch.id: ch for ch in channels}
            self.active = old_active & self.channels.keys()
            if self.active:
                self._kill()
                self._launch()

    def snapshot(self, ch: Channel) -> dict[str, Any]:
        now = time.time()
        active = ch.id in self.active
        state = self.state if active else "stopped"
        up = int(now - self.started_at) if self.started_at and state in ("running", "stalled") else 0
        p = ch.profile
        total = 0
        selected = [self.channels[cid] for cid in self.active if cid in self.channels]
        for current in selected or [ch]:
            pr = current.profile
            top = pr["vbr_max_kbps"] if pr["rate_mode"] == "vbr" else pr["video_kbps"]
            total += int(top) + (int(pr["audio_kbps"])
                                 if current.audio_stream_index is not None else 0)
        return {
            "id": ch.id, "name": ch.name, "state": state, "input": ch.input,
            "output": ch.output, "program_id": ch.program_id, "service_id": ch.service_id,
            "profile": f"{p['width']}x{p['height']} {p['rate_mode'].upper()} "
                       + (f"{p['vbr_min_kbps']}-{p['vbr_max_kbps']}" if p["rate_mode"] == "vbr"
                          else str(p["video_kbps"])) + " kbps",
            "rate_mode": p["rate_mode"], "video_kbps": p["video_kbps"],
            "vbr_min_kbps": p["vbr_min_kbps"], "vbr_max_kbps": p["vbr_max_kbps"],
            "target_kbps": int(total * 1.09),
            "bitrate_kbps": self.metrics.get("bitrate_kbps"),
            "fps": self.metrics.get("fps"), "speed": self.metrics.get("speed"),
            "dropped_frames": self.metrics.get("drop_frames"), "uptime_s": up,
            "restarts": self.restarts,
            "progress_age_s": round(now - self.last_progress, 1) if self.last_progress else None,
            "last_error": self.last_error,
        }

    def log_tail(self, n: int = 60) -> list[str]:
        return list(self.log)[-n:]

    def _log(self, msg: str) -> None:
        self.log.append(f"{time.strftime('%H:%M:%S')} {msg}")

    def _kill(self) -> None:
        proc = self.proc
        if proc and proc.poll() is None:
            try:
                proc.terminate()
                try:
                    proc.wait(timeout=3)
                except subprocess.TimeoutExpired:
                    proc.kill()
            except ProcessLookupError:
                pass

    def _run(self) -> None:
        restart = self.cfg.restart
        backoff = restart["backoff_min"]
        while not self.stop_evt.is_set():
            with self.lock:
                selected = [self.channels[cid] for cid in self.active if cid in self.channels]
            if not selected:
                break
            self.state = "starting"
            self.metrics = {}
            self.last_progress = None
            cmd = build_spts_command(selected[0], self.cfg.ffmpeg)
            self._log("starting SPTS: " + " ".join(cmd[-1:]))
            try:
                flags = subprocess.CREATE_NO_WINDOW if sys.platform == "win32" else 0
                self.proc = subprocess.Popen(
                    cmd, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True,
                    bufsize=1, encoding="utf-8", errors="replace", creationflags=flags)
            except (FileNotFoundError, OSError, ValueError) as exc:
                self.state = "failed"
                self.last_error = f"could not start FFmpeg: {exc}"
                self._log(self.last_error)
                return

            self.started_at = time.time()
            proc = self.proc
            threading.Thread(target=self._read_progress, args=(proc,), daemon=True).start()
            threading.Thread(target=self._read_stderr, args=(proc,), daemon=True).start()
            clean_since = time.time()
            while proc.poll() is None and not self.stop_evt.is_set():
                time.sleep(0.5)
                now = time.time()
                ref = self.last_progress or self.started_at
                if now - ref > restart["stall_seconds"]:
                    self.state = "stalled"
                    self.last_error = f"no SPTS output progress for {restart['stall_seconds']} s"
                    if now - ref > restart["stall_seconds"] * 3:
                        self._log("stalled too long, restarting SPTS encoder")
                        self._kill()
                else:
                    self.state = "running"
                    if now - clean_since > restart["healthy_after"]:
                        backoff = restart["backoff_min"]
                        self.last_error = ""

            if self.stop_evt.is_set():
                break
            if not self.want_running:
                break
            code = proc.returncode
            self.restarts += 1
            self.state = "restarting"
            if code not in (None, 0, -15):
                self.last_error = f"FFmpeg exited with code {code}"
            self._log(f"FFmpeg ended (code {code}); restart in {backoff}s")
            if self.stop_evt.wait(backoff):
                break
            backoff = min(backoff * 2, restart["backoff_max"])
        self._kill()
        self.state = "stopped"

    def _read_progress(self, proc: subprocess.Popen) -> None:
        block: dict[str, str] = {}
        for line in proc.stdout or ():
            line = line.strip()
            if "=" in line:
                k, v = line.split("=", 1)
                block[k] = v
                if k == "progress":
                    self._apply_progress(block)
                    block = {}

    def _apply_progress(self, block: dict[str, str]) -> None:
        def num(key: str) -> float | None:
            try:
                return float(block.get(key, "").replace("kbits/s", "").replace("x", "").strip())
            except ValueError:
                return None
        out_time = block.get("out_time_us") or block.get("out_time_ms")
        prev = self.metrics.get("_out_time")
        self.metrics.update({"bitrate_kbps": num("bitrate"), "fps": num("fps"),
                             "speed": num("speed"), "_out_time": out_time})
        if out_time and out_time != "N/A" and out_time != prev:
            self.last_progress = time.time()

    def _read_stderr(self, proc: subprocess.Popen) -> None:
        for line in proc.stderr or ():
            line = line.rstrip()
            if line:
                self._log(line)
                if "error" in line.lower() or "invalid" in line.lower():
                    self.last_error = line[:200]


class ChannelHandle:
    """Per-program API facade over its SPTS process."""
    def __init__(self, channel: Channel, group: MuxWorker):
        self.ch = channel
        self.group = group

    @property
    def state(self) -> str:
        return self.group.state if self.ch.id in self.group.active else "stopped"

    @property
    def want_running(self) -> bool:
        return self.ch.id in self.group.active

    def start(self) -> None:
        self.group.set_active(self.ch.id, True)

    def stop(self, wait: bool = False) -> None:
        self.group.set_active(self.ch.id, False)

    def restart(self) -> None:
        self.group.restart()

    def snapshot(self) -> dict[str, Any]:
        return self.group.snapshot(self.ch)

    def log_tail(self, n: int = 60) -> list[str]:
        return self.group.log_tail(n)


class Supervisor:
    def __init__(self, cfg: Config):
        self.cfg = cfg
        self.groups: dict[tuple[str, str, str, str], MuxWorker] = {}
        self.workers: dict[str, ChannelHandle] = {}
        self._split_legacy_shared_outputs()
        self._rebuild_groups()

    def _split_legacy_shared_outputs(self) -> None:
        """Migrate saved MPTS destinations to one output port per service."""
        by_socket: dict[tuple[str, str, int, str], list[Channel]] = {}
        for ch in self.cfg.channels:
            url = _normalise_url(ch.output)
            if url.startswith("udp://@"):
                url = "udp://" + url[len("udp://@"):]
            try:
                parsed = urlsplit(url)
                if parsed.hostname and parsed.port:
                    key = (parsed.scheme, parsed.hostname.lower(), parsed.port,
                           ch.output_local_address)
                else:
                    key = (parsed.scheme, parsed.netloc.lower(), 0,
                           ch.output_local_address)
            except ValueError as exc:
                raise ConfigError(f"channel '{ch.id}': invalid output UDP URL: {exc}") from exc
            by_socket.setdefault(key, []).append(ch)

        shared = {key: channels for key, channels in by_socket.items() if len(channels) > 1}
        if not shared:
            return
        if any(key[0] != "udp" or key[2] == 0 for key in shared):
            raise ConfigError("SPTS output requires a UDP IP:port for every service")

        occupied = {key for key, channels in by_socket.items() if key not in shared}
        changed = False
        for (scheme, host, first_port, interface), channels in shared.items():
            port = first_port
            for ch in sorted(channels, key=lambda item: (item.service_id, item.id)):
                key = (scheme, host, port, interface)
                while key in occupied and port <= 65535:
                    port += 1
                    key = (scheme, host, port, interface)
                if port > 65535:
                    raise ConfigError("No free UDP ports remain to split the saved MPTS outputs")
                ch.output = udp_url_with_port(ch.output, port)
                ch.raw["output"] = ch.output
                occupied.add(key)
                changed = True
                port += 1
        if changed:
            save_config(self.cfg)

    @staticmethod
    def _key(ch: Channel) -> tuple[str, str, str, str]:
        return ch.input, ch.output, ch.input_local_address, ch.output_local_address

    def _rebuild_groups(self) -> None:
        old_groups = self.groups
        self.groups = {}
        self.workers = {}
        by_key: dict[tuple[str, str, str, str], list[Channel]] = {}
        for ch in self.cfg.channels:
            by_key.setdefault(self._key(ch), []).append(ch)
        for key, channels in by_key.items():
            group = old_groups.get(key)
            if group:
                # Rebuilding the index after editing one channel must not
                # restart every other running SPTS worker. Only replace the
                # worker's channel objects when its own membership changed or
                # one of its channel objects was actually updated.
                unchanged = (len(group.channels) == len(channels) and
                             all(group.channels.get(ch.id) is ch for ch in channels))
                if not unchanged:
                    group.replace_channels(channels)
            else:
                group = MuxWorker(channels, self.cfg)
            self.groups[key] = group
            for ch in channels:
                self.workers[ch.id] = ChannelHandle(ch, group)

    def add_channels(self, items: list[dict[str, Any]]) -> list[ChannelHandle]:
        if not items:
            raise ConfigError("select at least one input program")
        ids = {ch.id for ch in self.cfg.channels}
        sids = {ch.service_id for ch in self.cfg.channels}
        used_outputs: set[str] = set()
        added: list[Channel] = []
        next_id = 1
        for item in items:
            while f"ch{next_id:03d}" in ids:
                next_id += 1
            raw = dict(item)
            if not str(raw.get("id", "")).strip():
                raw["id"] = f"ch{next_id:03d}"
            raw.setdefault("service_id", int(raw.get("program_id") or 1000 + next_id))
            raw.setdefault("autostart", True)
            ch = parse_channel(raw, next_id, self.cfg.profiles, ids, used_outputs, sids)
            ids.add(ch.id); sids.add(ch.service_id); added.append(ch)
            next_id += 1
        self.cfg.channels.extend(added)
        save_config(self.cfg)
        self._rebuild_groups()
        return [self.workers[ch.id] for ch in added]

    def add_channel(self, raw: dict[str, Any]) -> ChannelHandle:
        return self.add_channels([raw])[0]

    def update_channel(self, cid: str, changes: dict[str, Any]) -> ChannelHandle:
        handle = self.workers.get(cid)
        if not handle:
            raise ConfigError(f"unknown channel '{cid}'")
        ch = handle.ch
        raw = dict(ch.raw)
        raw["name"] = str(changes.get("name", ch.name)).strip() or ch.name
        if changes.get("type") in ("sd", "hd"):
            raw["profile"] = changes["type"]
        if changes.get("service_id") not in (None, ""):
            raw["service_id"] = int(changes["service_id"])
        over = dict(raw.get("overrides", {}))
        for key in ("video_kbps", "rate_mode", "vbr_min_kbps", "vbr_max_kbps"):
            if key in changes and changes[key] not in (None, ""):
                over[key] = changes[key]
        raw["overrides"] = over
        ids = {c.id for c in self.cfg.channels if c.id != cid}
        sids = {c.service_id for c in self.cfg.channels if c.id != cid}
        updated = parse_channel(raw, self.cfg.channels.index(ch) + 1, self.cfg.profiles,
                                ids, set(), sids)
        index = self.cfg.channels.index(ch)
        self.cfg.channels[index] = updated
        save_config(self.cfg)
        self._rebuild_groups()
        result = self.workers[cid]
        return result

    def remove_channel(self, cid: str) -> None:
        handle = self.workers.get(cid)
        if not handle:
            raise ConfigError(f"unknown channel '{cid}'")
        handle.group.set_active(cid, False)
        self.cfg.channels = [ch for ch in self.cfg.channels if ch.id != cid]
        save_config(self.cfg)
        self._rebuild_groups()

    def start_autostart(self) -> None:
        for group in self.groups.values():
            if group.active:
                group.start()

    def start_all(self) -> None:
        for group in self.groups.values():
            group.start()

    def stop_all(self) -> None:
        for group in self.groups.values():
            group.stop(wait=False)
        for group in self.groups.values():
            if group.thread:
                group.thread.join(timeout=10)

    def status(self) -> dict[str, Any]:
        chans = [h.snapshot() for h in self.workers.values()]
        counts = {state: 0 for state in STATES}
        for ch in chans:
            counts[ch["state"]] += 1
        return {"time": time.time(), "counts": counts, "channels": chans}
