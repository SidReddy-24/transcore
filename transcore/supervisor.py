"""Runs one ffmpeg process per channel, watches its health and restarts it on failure."""
from __future__ import annotations

import subprocess
import sys
import threading
import time
from collections import deque
from typing import Any

from .config import Channel, Config, ConfigError, parse_channel, save_config
from .ffcmd import build_command

# Messages ffmpeg prints when it joins a stream mid-GOP; harmless, so not shown as issues.
BENIGN = ("decode_slice_header", "non-existing pps", "no frame", "co located pocs",
          "missing reference", "mmco", "concealing", "error while decoding mb")

STATES = ("stopped", "starting", "running", "stalled", "restarting", "failed")


class ChannelWorker:
    def __init__(self, ch: Channel, cfg: Config):
        self.ch = ch
        self.cfg = cfg
        self.lock = threading.Lock()
        self.want_running = False
        self.state = "stopped"
        self.proc: subprocess.Popen | None = None
        self.thread: threading.Thread | None = None
        self.stop_evt = threading.Event()
        self.log: deque[str] = deque(maxlen=200)
        self.restarts = 0
        self.started_at: float | None = None
        self.last_progress: float | None = None
        self.metrics: dict[str, Any] = {}
        self.last_error = ""

    # ---- public control -------------------------------------------------
    def start(self) -> None:
        with self.lock:
            if self.thread and self.thread.is_alive():
                self.want_running = True
                return
            self.want_running = True
            self.stop_evt.clear()
            self.thread = threading.Thread(target=self._run, name=f"ch-{self.ch.id}", daemon=True)
            self.thread.start()

    def stop(self, wait: bool = True) -> None:
        with self.lock:
            self.want_running = False
            self.stop_evt.set()
        self._kill()
        if wait and self.thread:
            self.thread.join(timeout=10)
        self.state = "stopped"
        self.metrics = {}

    def restart(self) -> None:
        self._log("manual restart requested")
        self._kill()

    # ---- status ----------------------------------------------------------
    def snapshot(self) -> dict[str, Any]:
        now = time.time()
        up = int(now - self.started_at) if self.started_at and self.state in ("running", "stalled") else 0
        age = round(now - self.last_progress, 1) if self.last_progress else None
        return {
            "id": self.ch.id,
            "name": self.ch.name,
            "state": self.state,
            "input": self.ch.input,
            "output": self.ch.output,
            "profile": f"{self.ch.profile['width']}x{self.ch.profile['height']} "
                       + self._rate_text(),
            "target_kbps": self._target_kbps(),
            "bitrate_kbps": self.metrics.get("bitrate_kbps"),
            "fps": self.metrics.get("fps"),
            "speed": self.metrics.get("speed"),
            "dropped_frames": self.metrics.get("drop_frames"),
            "uptime_s": up,
            "restarts": self.restarts,
            "progress_age_s": age,
            "last_error": self.last_error,
        }

    def _rate_text(self) -> str:
        pr = self.ch.profile
        if pr["rate_mode"] == "vbr":
            return f"VBR {pr['vbr_min_kbps']}-{pr['vbr_max_kbps']} kbps"
        return f"CBR {pr['video_kbps']} kbps"

    def _target_kbps(self) -> int:
        pr = self.ch.profile
        top = pr["vbr_max_kbps"] if pr["rate_mode"] == "vbr" else pr["video_kbps"]
        base = top + pr["audio_kbps"]
        return int(base * 1.09) if pr["rate_mode"] == "cbr" and pr.get("cbr_ts") else base

    def log_tail(self, n: int = 60) -> list[str]:
        return list(self.log)[-n:]

    # ---- internals ---------------------------------------------------------
    def _log(self, msg: str) -> None:
        self.log.append(f"{time.strftime('%H:%M:%S')} {msg}")

    def _kill(self) -> None:
        p = self.proc
        if p and p.poll() is None:
            try:
                p.terminate()
                try:
                    p.wait(timeout=3)
                except subprocess.TimeoutExpired:
                    p.kill()
            except ProcessLookupError:
                pass

    def _run(self) -> None:
        rc = self.cfg.restart
        backoff = rc["backoff_min"]
        while self.want_running and not self.stop_evt.is_set():
            self.state = "starting"
            cmd = build_command(self.ch, self.cfg.ffmpeg)
            self._log("starting: " + " ".join(cmd[-1:]))
            self.metrics = {}
            self.last_progress = None
            try:
                flags = subprocess.CREATE_NO_WINDOW if sys.platform == "win32" else 0
                self.proc = subprocess.Popen(
                    cmd, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                    text=True, bufsize=1, encoding="utf-8", errors="replace",
                    creationflags=flags,
                )
            except FileNotFoundError:
                self.state = "failed"
                self.last_error = f"ffmpeg not found: {self.cfg.ffmpeg}"
                self._log(self.last_error)
                return

            self.started_at = time.time()
            threading.Thread(target=self._read_progress, args=(self.proc,), daemon=True).start()
            threading.Thread(target=self._read_stderr, args=(self.proc,), daemon=True).start()
            clean_since = time.time()

            while self.proc.poll() is None and not self.stop_evt.is_set():
                time.sleep(0.5)
                now = time.time()
                ref = self.last_progress or self.started_at
                if now - ref > rc["stall_seconds"]:
                    if self.state != "stalled":
                        self.state = "stalled"
                        self.last_error = f"no encoder output for {rc['stall_seconds']} s (input lost?)"
                        self._log(self.last_error)
                    if now - ref > rc["stall_seconds"] * 3:
                        self._log("stalled too long, restarting encoder")
                        self._kill()
                elif self.state == "stalled":
                    self.state = "running"
                    self._log("input recovered")
                if self.state == "running" and now - clean_since > rc["healthy_after"]:
                    backoff = rc["backoff_min"]
                    self.last_error = ""

            if self.stop_evt.is_set() or not self.want_running:
                break
            code = self.proc.returncode
            self.restarts += 1
            self.state = "restarting"
            if code not in (None, 0, -15):
                self.last_error = f"ffmpeg exited with code {code}"
            self._log(f"ffmpeg ended (code {code}); restart in {backoff}s")
            if self.stop_evt.wait(backoff):
                break
            backoff = min(backoff * 2, rc["backoff_max"])

        self._kill()
        self.state = "stopped"

    def _read_progress(self, proc: subprocess.Popen) -> None:
        block: dict[str, str] = {}
        for line in proc.stdout:  # type: ignore[union-attr]
            line = line.strip()
            if "=" not in line:
                continue
            k, v = line.split("=", 1)
            block[k] = v
            if k == "progress":
                self._apply_progress(block)
                block = {}

    def _apply_progress(self, b: dict[str, str]) -> None:
        def num(key: str) -> float | None:
            raw = b.get(key, "").replace("kbits/s", "").replace("x", "").strip()
            try:
                return float(raw)
            except ValueError:
                return None

        out_time = b.get("out_time_us") or b.get("out_time_ms")
        prev = self.metrics.get("_out_time")
        self.metrics.update({
            "bitrate_kbps": num("bitrate"),
            "fps": num("fps"),
            "speed": num("speed"),
            "drop_frames": int(b["drop_frames"]) if b.get("drop_frames", "").isdigit() else None,
            "_out_time": out_time,
        })
        # Only count it as progress when output time actually moves forward.
        if out_time and out_time != "N/A" and out_time != prev:
            self.last_progress = time.time()
            if self.state in ("starting", "stalled"):
                self.state = "running"

    def _read_stderr(self, proc: subprocess.Popen) -> None:
        for line in proc.stderr:  # type: ignore[union-attr]
            line = line.rstrip()
            if line:
                self._log(line)
                low = line.lower()
                if any(b in low for b in BENIGN):
                    continue
                if "error" in low or "invalid" in low or "no such" in low:
                    self.last_error = line[:200]


class Supervisor:
    def __init__(self, cfg: Config):
        self.cfg = cfg
        self.workers = {c.id: ChannelWorker(c, cfg) for c in cfg.channels}

    def add_channel(self, raw: dict) -> ChannelWorker:
        """Validate and add a channel at runtime, then save the config file."""
        ids = {c.id for c in self.cfg.channels}
        outs = {c.output for c in self.cfg.channels}
        sids = {c.service_id for c in self.cfg.channels}
        idx = len(self.cfg.channels) + 1
        ch = parse_channel(raw, idx, self.cfg.profiles, ids, outs, sids)
        self.cfg.channels.append(ch)
        w = ChannelWorker(ch, self.cfg)
        self.workers[ch.id] = w
        save_config(self.cfg)
        return w

    def remove_channel(self, cid: str) -> None:
        w = self.workers.get(cid)
        if not w:
            raise ConfigError(f"unknown channel '{cid}'")
        w.stop(wait=True)
        del self.workers[cid]
        self.cfg.channels = [c for c in self.cfg.channels if c.id != cid]
        save_config(self.cfg)

    def start_autostart(self) -> None:
        for w in self.workers.values():
            if w.ch.autostart:
                w.start()

    def start_all(self) -> None:
        for w in self.workers.values():
            w.start()

    def stop_all(self) -> None:
        for w in self.workers.values():
            w.stop(wait=False)
        for w in self.workers.values():
            if w.thread:
                w.thread.join(timeout=10)

    def status(self) -> dict[str, Any]:
        chans = [w.snapshot() for w in self.workers.values()]
        counts = {s: 0 for s in STATES}
        for c in chans:
            counts[c["state"]] += 1
        return {"time": time.time(), "counts": counts, "channels": chans}
