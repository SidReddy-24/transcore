"""HTTP API and dashboard for TransCore."""
from __future__ import annotations

import argparse
import atexit
import logging
import os
import signal
import subprocess
import sys
from pathlib import Path

from flask import Flask, abort, jsonify, request, send_from_directory

from .config import APP_DIR, ConfigError, load_config
from .ha import HAManager
from .supervisor import Supervisor

if getattr(sys, "frozen", False):
    STATIC = Path(getattr(sys, "_MEIPASS", Path(sys.executable).parent)) / "transcore" / "static"
else:
    STATIC = Path(__file__).parent / "static"


def create_app(config_path: str) -> tuple[Flask, Supervisor, HAManager]:
    cfg = load_config(config_path)
    sup = Supervisor(cfg)
    ha = HAManager(sup, cfg.ha)
    app = Flask(__name__, static_folder=str(STATIC), static_url_path="/static")
    token = os.environ.get("TRANSCORE_TOKEN", "")

    def guard() -> None:
        """If TRANSCORE_TOKEN is set, every control call must send it."""
        if token and request.headers.get("X-Token") != token:
            abort(401)

    def worker(cid: str):
        w = sup.workers.get(cid)
        if not w:
            abort(404)
        return w

    @app.get("/")
    def index():
        return send_from_directory(STATIC, "index.html")

    @app.get("/api/info")
    def info():
        try:
            out = subprocess.run([sup.cfg.ffmpeg, "-version"], capture_output=True, text=True,
                                 timeout=10).stdout.splitlines()[0]
            ok = True
        except Exception:
            out, ok = "", False
        return jsonify({"ffmpeg_ok": ok, "ffmpeg": sup.cfg.ffmpeg, "version": out})

    @app.post("/api/channels")
    def add_channel():
        guard()
        d = request.get_json(silent=True) or {}
        n = 1
        while f"ch{n:03d}" in sup.workers:
            n += 1
        cid = f"ch{n:03d}"
        kind = "hd" if d.get("type") == "hd" else "sd"
        over = {"rate_mode": d.get("rate_mode", "cbr")}
        if d.get("video_kbps"):
            over["video_kbps"] = int(d["video_kbps"])
        raw = {
            "id": cid,
            "name": (d.get("name") or cid).strip(),
            "profile": kind,
            "input": (d.get("input") or "").strip(),
            "output": (d.get("output") or "").strip(),
            "service_id": 1000 + n,
            "overrides": over,
        }
        try:
            w = sup.add_channel(raw)
        except (ConfigError, ValueError, TypeError) as exc:
            return jsonify({"error": str(exc)}), 400
        if ha.mode == "active":
            w.start()
        return jsonify(w.snapshot()), 201

    @app.delete("/api/channels/<cid>")
    def delete_channel(cid):
        guard()
        try:
            sup.remove_channel(cid)
        except ConfigError as exc:
            return jsonify({"error": str(exc)}), 404
        return jsonify({"ok": True})

    @app.get("/api/ha")
    def ha_info():
        return jsonify(ha.info())

    @app.post("/api/ha/activate")
    def ha_activate():
        guard()
        ha.go_active("manual switch-over", tell_peer=True)
        return jsonify(ha.info())

    @app.post("/api/ha/standby")
    def ha_standby():
        guard()
        ha.go_standby("manual standby")
        return jsonify(ha.info())

    @app.get("/api/status")
    def status():
        return jsonify(sup.status())

    @app.get("/api/channels/<cid>/log")
    def log(cid):
        return jsonify({"id": cid, "lines": worker(cid).log_tail(80)})

    @app.post("/api/channels/<cid>/<action>")
    def control(cid, action):
        guard()
        w = worker(cid)
        if action == "start":
            w.start()
        elif action == "stop":
            w.stop(wait=False)
        elif action == "restart":
            if w.state == "stopped":
                w.start()
            else:
                w.restart()
        else:
            abort(400)
        return jsonify(w.snapshot())

    @app.post("/api/all/<action>")
    def control_all(action):
        guard()
        if action == "start":
            sup.start_all()
        elif action == "stop":
            sup.stop_all()
        else:
            abort(400)
        return jsonify(sup.status())

    return app, sup, ha


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(prog="transcore", description="Live H.264 to MPEG-2 transcoder")
    ap.add_argument("-c", "--config", default=str(APP_DIR / "channels.yaml"),
                    help="path to channels YAML (default: channels.yaml next to the program)")
    ap.add_argument("--no-browser", action="store_true", help="do not open the dashboard automatically")
    ap.add_argument("--check", action="store_true", help="validate the config and exit")
    args = ap.parse_args(argv)

    try:
        app, sup, ha = create_app(args.config)
    except (ConfigError, OSError) as exc:
        print(f"config error: {exc}", file=sys.stderr)
        return 2
    if args.check:
        print(f"OK: {len(sup.workers)} channels")
        return 0

    logging.getLogger("werkzeug").setLevel(logging.WARNING)
    atexit.register(sup.stop_all)
    ha.decide_initial()
    try:
        signal.signal(signal.SIGTERM, lambda *_: sys.exit(0))
    except (ValueError, OSError):
        pass
    if ha.mode == "active":
        sup.start_autostart()
    ha.start()
    if getattr(sys, "frozen", False) and not args.no_browser:
        import threading, webbrowser
        threading.Timer(2.5, lambda: webbrowser.open(f"http://127.0.0.1:{sup.cfg.port}")).start()
    print(f"TransCore running: http://{sup.cfg.host}:{sup.cfg.port}  ({len(sup.workers)} channels)")
    try:
        app.run(host=sup.cfg.host, port=sup.cfg.port, threaded=True)
    except KeyboardInterrupt:
        pass
    return 0


if __name__ == "__main__":
    sys.exit(main())
