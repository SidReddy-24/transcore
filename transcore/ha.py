"""Active/standby failover between two TransCore nodes.

Both nodes run the same channel list. Only the ACTIVE node transcodes (so the same output
address is never driven twice). The STANDBY node polls the active node and takes over if the
active node stops answering, or answers but has nothing on air.
"""
from __future__ import annotations

import json
import threading
import time
import urllib.request
from typing import Any

from .supervisor import Supervisor

DEFAULT_HA = {"role": "off", "peer": "", "interval": 2, "fail_after": 6, "token": ""}


class HAManager:
    def __init__(self, sup: Supervisor, ha_cfg: dict[str, Any]):
        self.sup = sup
        self.cfg = {**DEFAULT_HA, **(ha_cfg or {})}
        self.role = self.cfg["role"]                  # off | primary | backup
        self.peer = self.cfg["peer"].rstrip("/")
        self.mode = "active"                          # active | standby
        self.since = time.time()
        self.reason = "single node"
        self.peer_ok: bool | None = None
        self.peer_info: dict[str, Any] = {}
        self._bad_since: float | None = None
        self._stop = threading.Event()
        self._thread: threading.Thread | None = None
        self.events: list[str] = []

    # ---- helpers ---------------------------------------------------------
    def _note(self, msg: str) -> None:
        self.events.append(f"{time.strftime('%H:%M:%S')} {msg}")
        self.events = self.events[-30:]

    def _peer_get(self, path: str, timeout: float = 2.0) -> dict | None:
        if not self.peer:
            return None
        try:
            with urllib.request.urlopen(self.peer + path, timeout=timeout) as r:
                return json.loads(r.read().decode())
        except Exception:
            return None

    def _peer_post(self, path: str, timeout: float = 5.0) -> bool:
        try:
            req = urllib.request.Request(self.peer + path, method="POST", data=b"")
            if self.cfg["token"]:
                req.add_header("X-Token", self.cfg["token"])
            urllib.request.urlopen(req, timeout=timeout).read()
            return True
        except Exception:
            return False

    def _counts(self) -> tuple[int, int]:
        ws = {id(w.group): w.group for w in self.sup.workers.values()}.values()
        return sum(1 for w in ws if w.state == "running"), sum(1 for w in ws if w.want_running)

    # ---- state -----------------------------------------------------------
    def info(self) -> dict[str, Any]:
        running, expected = self._counts()
        return {
            "role": self.role, "mode": self.mode, "since": self.since, "reason": self.reason,
            "running": running, "expected": expected, "peer_url": self.peer,
            "peer_ok": self.peer_ok, "peer_mode": self.peer_info.get("mode"),
            "events": self.events[-8:],
        }

    def decide_initial(self) -> None:
        """Called once at startup, before channels are started."""
        if self.role == "off":
            return
        peer = self._peer_get("/api/ha")
        self.peer_ok = peer is not None
        self.peer_info = peer or {}
        if self.role == "backup":
            self._set("standby", "backup node: waiting for primary")
        elif peer and peer.get("mode") == "active":
            self._set("standby", "peer is already active; staying standby")
        else:
            self._set("active", "primary node: peer not active")

    def _set(self, mode: str, reason: str) -> None:
        self.mode, self.reason, self.since = mode, reason, time.time()
        self._note(f"{mode.upper()}: {reason}")

    # ---- actions ---------------------------------------------------------
    def go_active(self, reason: str, tell_peer: bool = False) -> None:
        if tell_peer and self.peer:
            self._peer_post("/api/ha/standby")
            time.sleep(1.0)
        self._set("active", reason)
        self.sup.start_autostart()

    def go_standby(self, reason: str) -> None:
        self._set("standby", reason)
        self.sup.stop_all()

    # ---- monitor loop ------------------------------------------------------
    def start(self) -> None:
        if self.role == "off":
            return
        self._stop.clear()
        if self._thread and self._thread.is_alive():
            return
        self._thread = threading.Thread(target=self._loop, name="ha", daemon=True)
        self._thread.start()

    def stop(self) -> None:
        self._stop.set()

    def _loop(self) -> None:
        while not self._stop.wait(self.cfg["interval"]):
            peer = self._peer_get("/api/ha")
            self.peer_ok = peer is not None
            if peer:
                self.peer_info = peer
            if self.mode == "standby":
                self._watch_as_standby(peer)
            else:
                self._watch_as_active(peer)

    def _watch_as_standby(self, peer: dict | None) -> None:
        bad = ""
        if peer is None:
            bad = "peer not reachable"
        elif peer.get("mode") == "active":
            if peer.get("expected", 0) > 0 and peer.get("running", 0) == 0:
                bad = "peer has nothing on air"
        elif self.role == "primary":
            bad = "no node is active"      # only the primary breaks a both-standby tie
        if not bad:
            self._bad_since = None
            return
        now = time.time()
        self._bad_since = self._bad_since or now
        if now - self._bad_since >= self.cfg["fail_after"]:
            self.go_active(f"TAKEOVER: {bad} for {self.cfg['fail_after']} s")
            self._bad_since = None

    def _watch_as_active(self, peer: dict | None) -> None:
        # Both active (network split healed): the backup node steps down.
        if peer and peer.get("mode") == "active" and self.role == "backup":
            self.go_standby("primary node is active again; stepping down")
