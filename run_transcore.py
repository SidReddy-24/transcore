"""Entry point used when TransCore is packaged as TransCore.exe."""
from __future__ import annotations

import os
import sys
import traceback
from datetime import datetime, timezone
from pathlib import Path


def _startup_log() -> Path | None:
    """Return a writable per-user log path for failures in windowed builds."""
    if sys.platform != "win32":
        return None
    base = Path(os.environ.get("LOCALAPPDATA") or Path.home())
    return base / "TransCore" / "logs" / "startup.log"


def main() -> int:
    log_path = _startup_log()
    log_stream = None
    try:
        if log_path:
            log_path.parent.mkdir(parents=True, exist_ok=True)
            log_stream = log_path.open("a", encoding="utf-8", buffering=1)
            log_stream.write(f"\n[{datetime.now(timezone.utc).isoformat()}] Starting TransCore\n")
            # PyInstaller's --windowed build has no console, so preserve output
            # from startup and worker threads in a file the launcher can show.
            sys.stdout = sys.stderr = log_stream
        from transcore.app import main as app_main
        return app_main()
    except BaseException:
        detail = traceback.format_exc()
        if log_stream:
            log_stream.write(detail + "\n")
            log_stream.flush()
        else:
            sys.stderr.write(detail)
        if getattr(sys, "frozen", False):
            try:
                import tkinter.messagebox
                tkinter.messagebox.showerror(
                    "TransCore startup failed",
                    "TransCore could not start. Check the startup log at:\n\n"
                    + (str(log_path) if log_path else "the TransCore logs folder")
                    + "\n\nError:\n" + detail[-1800:])
            except Exception:
                pass
        return 1
    finally:
        if log_stream:
            log_stream.flush()
            log_stream.close()


if __name__ == "__main__":
    sys.exit(main())
