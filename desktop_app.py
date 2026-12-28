"""Native Windows desktop entrypoint for Compound Compass (PyWebView + embedded FastAPI)."""

from __future__ import annotations

import logging
import os
import socket
import sys
import threading
import time
import urllib.request
from pathlib import Path

# PyInstaller --windowed sets sys.stdout/sys.stderr to None; redirect safely before importing uvicorn/logging
if sys.stdout is None:
    sys.stdout = open(os.devnull, "w", encoding="utf-8")
if sys.stderr is None:
    sys.stderr = open(os.devnull, "w", encoding="utf-8")

import uvicorn

if getattr(sys, "frozen", False):
    ROOT_DIR = Path(getattr(sys, "_MEIPASS", Path(sys.executable).resolve().parent))
else:
    ROOT_DIR = Path(__file__).resolve().parent
if str(ROOT_DIR) not in sys.path:
    sys.path.insert(0, str(ROOT_DIR))

from backend.app.main import app  # noqa: E402


def _pick_free_port(preferred: int = 18765) -> int:
    for port in (preferred, 0):
        with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
            try:
                s.bind(("127.0.0.1", port))
                return int(s.getsockname()[1])
            except OSError:
                continue
    return 18765


def _wait_for_server(url: str, timeout_sec: float = 12.0) -> bool:
    deadline = time.time() + timeout_sec
    opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))
    while time.time() < deadline:
        try:
            with opener.open(f"{url}/api/health", timeout=1.5) as resp:
                if resp.status == 200:
                    return True
        except Exception:
            time.sleep(0.15)
    return False


def main() -> int:
    smoke_mode = "--smoke-test" in sys.argv
    logging.basicConfig(level=logging.WARNING)

    port = _pick_free_port(18765)
    url = f"http://127.0.0.1:{port}"

    # log_config=None avoids uvicorn default TTY formatter crash in --windowed GUI EXEs
    config = uvicorn.Config(
        app=app,
        host="127.0.0.1",
        port=port,
        log_config=None,
        access_log=False,
    )
    server = uvicorn.Server(config)
    server_thread = threading.Thread(target=server.run, daemon=True)
    server_thread.start()

    ready = _wait_for_server(url, timeout_sec=12.0)
    if not ready:
        server.should_exit = True
        return 2

    if smoke_mode:
        opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))
        with opener.open(f"{url}/", timeout=5) as r_html:
            html_ok = r_html.status == 200 and b"root" in r_html.read(2048)
        with opener.open(f"{url}/api/health", timeout=5) as r_api:
            api_ok = r_api.status == 200
        server.should_exit = True
        server_thread.join(timeout=3.0)
        return 0 if (html_ok and api_ok) else 3

    try:
        import webview

        webview.create_window(
            title="复利罗盘 · 支付宝场外 ETF 桌面工作台",
            url=url,
            width=1360,
            height=860,
            min_size=(980, 680),
            text_select=True,
            confirm_close=False,
        )
        webview.start(gui="edgechromium")
    finally:
        server.should_exit = True
        server_thread.join(timeout=3.0)

    return 0


if __name__ == "__main__":
    raise SystemExit(main())
