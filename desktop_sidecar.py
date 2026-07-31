#!/usr/bin/env python3
"""Self-contained localhost server embedded by the Tauri desktop application."""

from __future__ import annotations

import os
import sys
import threading
import time
from pathlib import Path


def application_data_root() -> Path:
    if sys.platform == "darwin":
        return Path.home() / "Library" / "Application Support" / "MarkItDownWebUI2"
    if os.name == "nt":
        return Path(os.getenv("LOCALAPPDATA", Path.home() / "AppData" / "Local")) / "MarkItDownWebUI2"
    return Path(os.getenv("XDG_DATA_HOME", Path.home() / ".local" / "share")) / "markitdown-webui2"


def main() -> None:
    root = application_data_root()
    root.mkdir(parents=True, exist_ok=True)
    log_stream = (root / "desktop-sidecar.log").open(
        "a",
        encoding="utf-8",
        buffering=1,
    )
    sys.stdout = log_stream
    sys.stderr = log_stream
    os.environ.setdefault("MARKITDOWN_UPLOAD_DIR", str(root / "uploads"))
    os.environ.setdefault("MARKITDOWN_DATA_DIR", str(root / "data"))
    os.environ.setdefault("MARKITDOWN_BATCH_DIR", str(root / "batches"))
    os.environ.setdefault("MINERU_API_TOKEN_FILE", str(root / "mineru-token"))
    os.environ.setdefault("MARKITDOWN_DESKTOP", "1")
    os.environ.setdefault("PORT", "51245")

    from app import app
    from werkzeug.serving import make_server

    port = int(os.environ["PORT"])
    server = make_server("127.0.0.1", port, app, threaded=True)
    parent_pid = int(
        os.getenv("MARKITDOWN_DESKTOP_PARENT_PID", str(os.getppid()))
    )

    def parent_is_alive() -> bool:
        if os.name == "nt":
            import ctypes

            synchronize = 0x00100000
            handle = ctypes.windll.kernel32.OpenProcess(
                synchronize,
                False,
                parent_pid,
            )
            if not handle:
                return False
            ctypes.windll.kernel32.CloseHandle(handle)
            return True
        try:
            os.kill(parent_pid, 0)
            return True
        except (OSError, ProcessLookupError):
            return False

    def stop_with_parent() -> None:
        while True:
            time.sleep(1)
            if not parent_is_alive():
                server.shutdown()
                return

    threading.Thread(
        target=stop_with_parent,
        daemon=True,
        name="desktop-parent-watch",
    ).start()
    print(f"READY http://127.0.0.1:{port}", flush=True)
    server.serve_forever()


if __name__ == "__main__":
    main()
