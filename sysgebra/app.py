"""Desktop entry point for SysGebra using PyWebView + local FastAPI server."""

from __future__ import annotations

import socket
import sys
import threading
import time
from pathlib import Path

import uvicorn
import webview

from sysgebra.server import app as fastapi_app

ROOT_DIR = Path(__file__).resolve().parent.parent
ICON_PATH = ROOT_DIR / "assets" / "sysgebra_icon.ico"


def _find_free_port() -> int:
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
        s.bind(("127.0.0.1", 0))
        return int(s.getsockname()[1])


def _run_server(port: int) -> None:
    uvicorn.run(
        fastapi_app,
        host="127.0.0.1",
        port=port,
        log_level="warning",
        access_log=False,
    )


def _wait_for_server(port: int, timeout: float = 10.0) -> bool:
    deadline = time.time() + timeout
    while time.time() < deadline:
        try:
            with socket.create_connection(("127.0.0.1", port), timeout=0.25):
                return True
        except OSError:
            time.sleep(0.08)
    return False


class DesktopApi:
    """JS-to-Python bridge for native file save dialogs in PyWebView."""

    def save_png_base64(self, filename: str, b64_data: str) -> str:
        import base64

        if not webview.windows:
            return ""
        win = webview.windows[0]
        save_path = win.create_file_dialog(
            webview.FileDialog.SAVE if hasattr(webview, "FileDialog") else webview.SAVE_DIALOG,
            save_filename=filename,
            file_types=("PNG Image (*.png)",),
        )
        if not save_path:
            return ""
        target = save_path[0] if isinstance(save_path, (list, tuple)) else save_path
        raw = base64.b64decode(b64_data)
        Path(target).write_bytes(raw)
        return str(target)


def main() -> None:
    port = _find_free_port()
    t = threading.Thread(target=_run_server, args=(port,), daemon=True)
    t.start()
    _wait_for_server(port)

    api = DesktopApi()
    window = webview.create_window(
        title="SysGebra — Linear System Suite",
        url=f"http://127.0.0.1:{port}/",
        width=1380,
        height=880,
        min_size=(1024, 680),
        js_api=api,
        background_color="#FFFFFF",
    )

    icon_str = str(ICON_PATH) if ICON_PATH.exists() else None
    try:
        webview.start(icon=icon_str, debug=False)
    except TypeError:
        # Fallback if platform backend doesn't accept icon kwarg
        webview.start(debug=False)


if __name__ == "__main__":
    main()
