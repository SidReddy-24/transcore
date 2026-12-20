"""HTTP API and dashboard for TransCore."""
from __future__ import annotations

import argparse
import atexit
import json
import logging
import os
import socket
import shutil
import signal
import subprocess
import sys
from pathlib import Path
from urllib.parse import urlsplit

from flask import Flask, abort, jsonify, request, send_from_directory

from .config import APP_DIR, ConfigError, load_config, normalize_local_address
from .ffcmd import _normalise_url, _prepare_input, udp_url_with_port
from .ha import HAManager
from .licensing import LicenseManager
from .supervisor import Supervisor
import psutil

if getattr(sys, "frozen", False):
    STATIC = Path(getattr(sys, "_MEIPASS", Path(sys.executable).parent)) / "transcore" / "static"
else:
    STATIC = Path(__file__).parent / "static"


def allocate_spts_outputs(base_url: str, count: int,
                          occupied: set[tuple[str, int]] | None = None) -> list[str]:
    """Allocate one UDP output port per selected program, skipping used ports."""
    if count < 1:
        return []
    occupied = set(occupied or ())
    try:
        normalized_url = _normalise_url(base_url)
        if normalized_url.startswith("udp://@"):
            normalized_url = "udp://" + normalized_url[len("udp://@"):]
        base = urlsplit(normalized_url)
        host = (base.hostname or "").lower()
        first_port = base.port
    except ValueError as exc:
        raise ValueError("Enter a valid UDP output IP and starting port.") from exc
    if base.scheme.lower() != "udp" or not host or first_port is None:
        raise ValueError("Enter a UDP output URL with an IP address and starting port.")
    outputs = []
    port = first_port
    for _ in range(count):
        while (host, port) in occupied and port <= 65535:
            port += 1
        if port > 65535:
            raise ValueError("No free UDP ports remain after the selected output port.")
        outputs.append(udp_url_with_port(base_url, port))
        occupied.add((host, port))
        port += 1
    return outputs


def _is_protected_install_location() -> bool:
    """Allow normal Windows installation paths, but block running from Downloads."""
    if os.name != "nt" or not getattr(sys, "frozen", False):
        return True
    if not bool(getattr(sys, "TRANSCORE_LICENSE_REQUIRED", True)):
        return True
    executable = os.path.normcase(os.path.realpath(sys.executable))
    roots = [os.environ.get("ProgramFiles"), os.environ.get("ProgramFiles(x86)"),
             os.environ.get("ProgramW6432")]
    local_app_data = os.environ.get("LOCALAPPDATA")
    if local_app_data:
        roots.append(str(Path(local_app_data) / "Programs" / "TransCore"))
    for root in filter(None, roots):
        root = os.path.normcase(os.path.realpath(root))
        try:
            if os.path.commonpath((executable, root)) == root:
                return True
        except ValueError:
            pass
    return False


def _default_config_path() -> Path:
    if os.name == "nt" and getattr(sys, "frozen", False):
        base = Path(os.environ.get("LOCALAPPDATA") or Path.home()) / "TransCore"
        base.mkdir(parents=True, exist_ok=True)
        target = base / "channels.yaml"
        if not target.exists():
            source = APP_DIR / "channels.yaml"
            if source.is_file():
                shutil.copy2(source, target)
        return target
    return APP_DIR / "channels.yaml"


def licensed_channel_limit(licensing: LicenseManager) -> int:
    state = licensing.status()
    # The no-license development/unlicensed build has no sales entitlement cap.
    return int(state.get("max_channels", 2000))


def create_app(config_path: str) -> tuple[Flask, Supervisor, HAManager]:
    cfg = load_config(config_path)
    sup = Supervisor(cfg)
    ha = HAManager(sup, cfg.ha)
    app = Flask(__name__, static_folder=str(STATIC), static_url_path="/static")
    token = os.environ.get("TRANSCORE_TOKEN", "")
    license_required = bool(getattr(sys, "TRANSCORE_LICENSE_REQUIRED", getattr(sys, "frozen", False)))
    licensing = LicenseManager(APP_DIR, strict=license_required)
    app.extensions["transcore_license"] = licensing
    # Start activation on the first packaged launch, even before a user opens a channel.
    licensing.status()

    @app.before_request
    def enforce_license():
        if not licensing.strict or request.method in ("GET", "HEAD", "OPTIONS"):
            return None
        if request.path == "/api/license/activate":
            return None
        # Preserve stop controls after expiry so operators can always take channels off air.
        if request.path.endswith("/stop") or request.path == "/api/all/stop":
            return None
        state = licensing.status()
        if not state["valid"]:
            return jsonify({"error": state.get("message") or "A valid TransCore license is required.",
                            "license": state}), 403
        configured = len(sup.workers)
        limit = int(state.get("max_channels", 2000))
        if configured > limit and request.method != "GET":
            if not (request.method == "DELETE" and request.path.startswith("/api/channels/")):
                if not (request.path.endswith("/stop") or request.path == "/api/all/stop"):
                    return jsonify({"error": f"The configuration has {configured} programs, but this license allows {limit}. "
                                              "Delete programs until the total is within the licensed limit."}), 403
        return None

    @app.get("/api/license")
    def license_status():
        state = licensing.status()
        state["configured_channels"] = len(sup.workers)
        state["over_channel_limit"] = bool(
            state.get("valid") and len(sup.workers) > int(state.get("max_channels", 2000)))
        return jsonify(state)

    @app.post("/api/license/activate")
    def activate_license():
        guard()
        data = request.get_json(silent=True) or {}
        license_text = str(data.get("activation_key", "")).strip()
        if not license_text:
            return jsonify({"error": "Paste the TransCore activation key first."}), 400
        was_valid = licensing.status().get("valid", False)
        try:
            state = licensing.activate(license_text)
        except (ValueError, OSError) as exc:
            return jsonify({"error": str(exc)}), 400
        if not state.get("valid"):
            return jsonify({"error": state.get("message") or "This license is not valid for this PC.",
                            "license": state}), 400
        if not was_valid:
            ha.decide_initial()
            if ha.role == "off":
                ha.mode = "active"
            if ha.mode == "active":
                sup.start_autostart()
            ha.start()
        return jsonify(state)

    def guard() -> None:
        """If TRANSCORE_TOKEN is set, every control call must send it."""
        if token and request.headers.get("X-Token") != token:
            abort(401)

    def worker(cid: str):
        w = sup.workers.get(cid)
        if not w:
            abort(404)
        return w

    @app.get("/api/interfaces")
    def network_interfaces():
        stats = psutil.net_if_stats()
        interfaces = []
        for name, addresses in psutil.net_if_addrs().items():
            state = stats.get(name)
            for address in addresses:
                if address.family != socket.AF_INET:
                    continue
                if address.address.startswith(("127.", "169.254.")):
                    continue
                interfaces.append({
                    "name": name,
                    "address": address.address,
                    "is_up": bool(state and state.isup),
                })
        interfaces.sort(key=lambda item: (item["name"].lower(), item["address"]))
        return jsonify({"interfaces": interfaces})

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
        limit = licensed_channel_limit(licensing)
        if len(sup.workers) >= limit:
            return jsonify({"error": f"This license allows up to {limit} configured programs."}), 403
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
            "input_local_address": d.get("input_local_address", d.get("local_address", "")),
            "output_local_address": d.get("output_local_address", d.get("local_address", "")),
            "overrides": over,
        }
        try:
            w = sup.add_channel(raw)
        except (ConfigError, ValueError, TypeError) as exc:
            return jsonify({"error": str(exc)}), 400
        if ha.mode == "active":
            w.start()
        return jsonify(w.snapshot()), 201

    @app.post("/api/probe")
    def probe_input():
        guard()
        data = request.get_json(silent=True) or {}
        source = str(data.get("input", "")).strip()
        try:
            input_local_address = normalize_local_address(
                data.get("input_local_address", data.get("local_address")))
        except ConfigError as exc:
            return jsonify({"error": str(exc)}), 400
        if not source:
            return jsonify({"error": "Enter the input stream URL first."}), 400
        ffprobe = Path(sup.cfg.ffmpeg).with_name("ffprobe.exe" if sys.platform == "win32" else "ffprobe")
        if not ffprobe.exists():
            discovered = shutil.which("ffprobe")
            if not discovered:
                return jsonify({"error": "ffprobe was not found beside FFmpeg or on PATH."}), 503
            ffprobe = Path(discovered)
        command = [str(ffprobe), "-v", "error", "-analyzeduration", "8000000",
                   "-probesize", "8000000", "-show_programs", "-show_streams",
                   "-of", "json", "-i", _prepare_input(source, input_local_address)]
        try:
            result = subprocess.run(command, capture_output=True, text=True, timeout=30)
            if result.returncode:
                detail = (result.stderr or "Could not read programs from this input.").strip()
                return jsonify({"error": detail[-1200:]}), 422
            probe = json.loads(result.stdout or "{}")
        except subprocess.TimeoutExpired:
            return jsonify({"error": "Input probing timed out after 30 seconds. Check the multicast route and port."}), 408
        except (OSError, json.JSONDecodeError) as exc:
            return jsonify({"error": f"Could not probe input: {exc}"}), 422
        programs = []
        for program in probe.get("programs", []):
            streams = program.get("streams", [])
            videos = [s for s in streams if s.get("codec_type") == "video"]
            audios = [s for s in streams if s.get("codec_type") == "audio"]
            if not videos:
                continue
            tags = program.get("tags", {})
            programs.append({
                "program_id": int(program.get("program_id", 0)),
                "name": tags.get("service_name") or f"Program {program.get('program_id', '?')}",
                "video_stream_index": int(videos[0]["index"]),
                "audio_stream_index": int(audios[0]["index"]) if audios else None,
                "width": videos[0].get("width"), "height": videos[0].get("height"),
                "video_codec": videos[0].get("codec_name"),
                "audio_codec": audios[0].get("codec_name") if audios else None,
            })
        if not programs:
            return jsonify({"error": "No video programs found. Confirm the input is an unencrypted MPEG transport stream."}), 422
        return jsonify({"programs": programs})

    @app.post("/api/channels/batch")
    def add_programs():
        guard()
        data = request.get_json(silent=True) or {}
        source = str(data.get("input", "")).strip()
        output = str(data.get("output", "")).strip()
        raw_programs = data.get("programs") or []
        if not source or not output or not raw_programs:
            return jsonify({"error": "Input, output, and at least one selected program are required."}), 400
        selected_programs = sorted(raw_programs, key=lambda item: int(item.get("program_id", 0)))
        limit = licensed_channel_limit(licensing)
        if len(sup.workers) + len(selected_programs) > limit:
            return jsonify({"error": f"This license allows up to {limit} configured programs; "
                                      f"{len(sup.workers)} are already configured."}), 403
        occupied_outputs = set()
        for current in sup.cfg.channels:
            try:
                normalized_output = _normalise_url(current.output)
                if normalized_output.startswith("udp://@"):
                    normalized_output = "udp://" + normalized_output[len("udp://@"):]
                destination = urlsplit(normalized_output)
                if destination.hostname and destination.port:
                    occupied_outputs.add((destination.hostname.lower(), destination.port))
            except ValueError:
                continue
        try:
            output_urls = allocate_spts_outputs(output, len(selected_programs), occupied_outputs)
        except (ValueError, TypeError) as exc:
            return jsonify({"error": str(exc)}), 400
        entries = []
        legacy_local_address = data.get("local_address", "")
        for item, channel_output in zip(selected_programs, output_urls):
            entries.append({
                "id": str(item.get("id", "")).strip(),
                "name": str(item.get("name", "")).strip(),
                "input": source, "output": channel_output,
                "input_local_address": data.get("input_local_address", legacy_local_address),
                "output_local_address": data.get("output_local_address", legacy_local_address),
                "program_id": int(item["program_id"]),
                "video_stream_index": int(item["video_stream_index"]),
                "audio_stream_index": (int(item["audio_stream_index"])
                                        if item.get("audio_stream_index") is not None else None),
                "service_id": int(item.get("service_id") or item["program_id"] or 1000),
                "profile": "hd" if item.get("type") == "hd" else "sd",
                "overrides": {
                    "rate_mode": item.get("rate_mode", "cbr"),
                    "video_kbps": int(item.get("video_kbps", 3500)),
                    "vbr_min_kbps": item.get("vbr_min_kbps"),
                    "vbr_max_kbps": item.get("vbr_max_kbps"),
                },
            })
        try:
            handles = sup.add_channels(entries)
            for group in {id(handle.group): handle.group for handle in handles}.values():
                group.start_channels(handle.ch.id for handle in handles if handle.group is group)
        except (ConfigError, ValueError, TypeError, KeyError) as exc:
            return jsonify({"error": str(exc)}), 400
        return jsonify({"channels": [h.snapshot() for h in handles]}), 201

    @app.delete("/api/channels/<cid>")
    def delete_channel(cid):
        guard()
        try:
            sup.remove_channel(cid)
        except ConfigError as exc:
            return jsonify({"error": str(exc)}), 404
        state = licensing.status()
        if (state.get("valid") and len(sup.workers) <= int(state.get("max_channels", 2000))
                and "channel limit" in ha.reason):
            ha.decide_initial()
            if ha.role == "off":
                ha.mode = "active"
            if ha.mode == "active":
                sup.start_autostart()
            ha.start()
        return jsonify({"ok": True})

    @app.put("/api/channels/<cid>")
    def edit_channel(cid):
        guard()
        data = request.get_json(silent=True) or {}
        try:
            handle = sup.update_channel(cid, data)
            return jsonify(handle.snapshot())
        except (ConfigError, ValueError, TypeError) as exc:
            return jsonify({"error": str(exc)}), 400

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
    if not _is_protected_install_location():
        message = ("Please run TransCore-Client-Setup.exe first. It installs TransCore "
                   "for your Windows user. Do not launch TransCore.exe from Downloads or Desktop.")
        if getattr(sys, "frozen", False):
            try:
                import tkinter.messagebox
                tkinter.messagebox.showerror("TransCore installation required", message)
            except Exception:
                print(message, file=sys.stderr)
        else:
            print(message, file=sys.stderr)
        return 4

    ap = argparse.ArgumentParser(prog="transcore", description="Live H.264 to MPEG-2 transcoder")
    ap.add_argument("-c", "--config", default=str(_default_config_path()),
                    help="path to channels YAML (default: channels.yaml next to the program)")
    ap.add_argument("--no-browser", action="store_true", help="do not open the dashboard automatically")
    ap.add_argument("--check", action="store_true", help="validate the config and exit")
    args = ap.parse_args(argv)

    try:
        app, sup, ha = create_app(args.config)
    except (ConfigError, OSError) as exc:
        print(f"config error: {exc}", file=sys.stderr)
        return 2
    licensing = app.extensions["transcore_license"]
    license_state = licensing.status()
    if args.check:
        if not license_state["valid"]:
            print(f"TransCore license error: {license_state.get('message', 'invalid license')}", file=sys.stderr)
            return 3
        print(f"OK: {len(sup.workers)} channels; {license_state['type']} license valid")
        return 0

    logging.getLogger("werkzeug").setLevel(logging.WARNING)
    atexit.register(sup.stop_all)
    within_channel_limit = (len(sup.workers) <= int(license_state.get("max_channels", 2000)))
    if license_state["valid"] and within_channel_limit:
        ha.decide_initial()
    else:
        reason = ("license activation required" if not license_state["valid"]
                  else "configured programs exceed the license channel limit")
        ha.go_standby(reason)
    if licensing.strict:
        import threading
        import time
        def monitor_license() -> None:
            while True:
                time.sleep(5)
                if not licensing.status()["valid"]:
                    sup.stop_all()
                    ha.stop()
        threading.Thread(target=monitor_license, name="transcore-license-monitor", daemon=True).start()
    try:
        signal.signal(signal.SIGTERM, lambda *_: sys.exit(0))
    except (ValueError, OSError):
        pass
    if license_state["valid"] and within_channel_limit and ha.mode == "active":
        sup.start_autostart()
    if license_state["valid"] and within_channel_limit:
        ha.start()
    print(f"TransCore running: {len(sup.workers)} programs, {len(sup.groups)} SPTS output(s)")
    if getattr(sys, "frozen", False) and not args.no_browser:
        server = None
        try:
            import threading
            import webview
            from werkzeug.serving import make_server
            bind_host = sup.cfg.host
            server = make_server(bind_host, sup.cfg.port, app, threaded=True)
            thread = threading.Thread(target=server.serve_forever, name="transcore-http", daemon=True)
            thread.start()
            url_host = "127.0.0.1" if bind_host in ("0.0.0.0", "::") else bind_host
            webview.create_window("TransCore", f"http://{url_host}:{sup.cfg.port}",
                                  width=1380, height=900, min_size=(980, 680))
            webview.start(gui="edgechromium")
        except Exception as exc:
            logging.exception("Desktop window startup failed")
            try:
                import tkinter.messagebox
                tkinter.messagebox.showerror(
                    "TransCore could not open",
                    "TransCore could not initialize its desktop window.\n\n"
                    "If this is the first launch, install WebView2 using the included WebView2Setup.exe, then try again. "
                    "If the error mentions Python.Runtime.dll, close this message and "
                    "extract the complete TransCore folder and start TransCore.exe directly.\n\n"
                    "Technical detail: " + str(exc))
            except Exception:
                print(f"Desktop window failed: {exc}", file=sys.stderr)
            return 2
        finally:
            if server:
                server.shutdown()
            ha.stop()
            sup.stop_all()
        return 0
    try:
        app.run(host=sup.cfg.host, port=sup.cfg.port, threaded=True)
    except KeyboardInterrupt:
        pass
    return 0


if __name__ == "__main__":
    sys.exit(main())
