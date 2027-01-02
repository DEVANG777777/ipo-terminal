"""Native Windows Desktop App launcher for IPO Research Terminal.

Features:
  • Opens in a clean standalone native window (pywebview / Microsoft Edge WebView2) — no address bar or tabs!
  • Automatic fallback to Edge/Chrome --app mode if pywebview/WebView2 isn't available.
  • Starts FastAPI + Uvicorn embedded on 127.0.0.1 (prefers port 8000, auto-picks free port if busy).
  • Redirects stdout/stderr to backend/data/desktop_app.log when launched via pythonw.exe (no crash!).
  • Automatically and cleanly shuts down the backend server the moment you close the app window.
  • Preserves your local GEMINI_API_KEY, SQLite DB, and Headless Chrome PDF export seamlessly.

Usage:
    pythonw desktop_app.py         # silent desktop app launch (no console window)
    python desktop_app.py          # launch with console logs
    python desktop_app.py --smoke-test  # verify backend startup/health/shutdown without opening GUI
"""
from __future__ import annotations

import os
import shutil
import socket
import subprocess
import sys
import tempfile
import threading
import time
import urllib.request
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parent
BACKEND_DIR = PROJECT_ROOT / "backend"
LOG_PATH = BACKEND_DIR / "data" / "desktop_app.log"
ICON_PATH = PROJECT_ROOT / "ipo_terminal.ico"


def _ensure_stdio_for_pythonw() -> None:
    """Under pythonw.exe, sys.stdout and sys.stderr are None — uvicorn crashes unless redirected."""
    LOG_PATH.parent.mkdir(parents=True, exist_ok=True)
    if sys.stdout is None or sys.stderr is None:
        log_file = open(LOG_PATH, "a", encoding="utf-8", buffering=1)
        if sys.stdout is None:
            sys.stdout = log_file
        if sys.stderr is None:
            sys.stderr = log_file


def _pick_free_port(preferred: int = 8000) -> int:
    for port in (preferred, 0):
        with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
            try:
                s.bind(("127.0.0.1", port))
                return int(s.getsockname()[1])
            except OSError:
                continue
    raise RuntimeError("Could not bind a local port for IPO Terminal server.")


def _wait_for_health(url: str, timeout_s: float = 20.0) -> bool:
    if not url.startswith("http://127.0.0.1:"):
        raise ValueError(f"Unsafe healthcheck URL: {url}")
    deadline = time.time() + timeout_s
    while time.time() < deadline:
        try:
            with urllib.request.urlopen(f"{url}/api/health", timeout=2) as resp:  # nosec B310 - strictly 127.0.0.1 HTTP
                if resp.status == 200:
                    return True
        except Exception:
            time.sleep(0.25)
    return False


def _launch_browser_app_fallback(url: str, find_browser_fn) -> None:
    """Fallback standalone app window using Edge/Chrome --app mode (blocks until closed)."""
    browser = find_browser_fn()
    if not browser:
        raise RuntimeError(
            "pywebview અને Chrome/Edge બંને ઉપલબ્ધ નથી. "
            "મહેરબાની કરીને `pip install pywebview` ચલાવો અથવા Google Chrome ઇન્સ્ટોલ કરો."
        )
    with tempfile.TemporaryDirectory(prefix="ipo_desktop_profile_") as tmp_profile:
        proc = subprocess.Popen(
            [
                browser,
                f"--app={url}",
                "--window-size=1360,860",
                f"--user-data-dir={tmp_profile}",
                "--no-first-run",
                "--disable-sync",
            ],
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
        )
        proc.wait()


def _show_error_dialog(message: str) -> None:
    try:
        import ctypes
        ctypes.windll.user32.MessageBoxW(0, message, "IPO Research Terminal", 0x10)
    except Exception:
        print(f"[ERROR] {message}", file=sys.stderr, flush=True)


def main() -> int:
    _ensure_stdio_for_pythonw()
    smoke_test = "--smoke-test" in sys.argv
    os.chdir(str(BACKEND_DIR))
    sys.path.insert(0, str(BACKEND_DIR))

    import uvicorn
    import app.config  # noqa: F401 (IPv4 patch + dirs)
    from app.config import find_browser_executable
    from app.main import app as fastapi_app

    port = _pick_free_port(8000)
    url = f"http://127.0.0.1:{port}"

    config = uvicorn.Config(
        fastapi_app,
        host="127.0.0.1",
        port=port,
        log_level="warning",
        access_log=False,
    )
    server = uvicorn.Server(config)

    # uvicorn installs signal handlers unless disabled in a worker thread
    server.install_signal_handlers = lambda: None  # type: ignore[method-assign]
    server_thread = threading.Thread(target=server.run, name="ipo-uvicorn", daemon=True)
    server_thread.start()

    try:
        if not _wait_for_health(url, timeout_s=20.0):
            raise RuntimeError("IPO Terminal બેકએન્ડ સર્વર શરૂ થવામાં નિષ્ફળ ગયું.")

        if smoke_test:
            print(f"[SMOKE] OK url={url} icon_exists={ICON_PATH.exists()}", flush=True)
            return 0

        # Primary: Native pywebview desktop window (Edge WebView2)
        closed_normally = False
        try:
            import webview

            webview.settings["ALLOW_DOWNLOADS"] = True
            webview.settings["OPEN_EXTERNAL_LINKS_IN_BROWSER"] = True
            webview.settings["SHOW_DEFAULT_MENUS"] = True

            window_ref: list = []

            def _apply_webview_settings_and_zoom(factor: float | None = None) -> bool:
                if not window_ref:
                    return False
                form = getattr(window_ref[0], "native", None)
                if form is None:
                    return False
                result = {"ok": False}
                try:
                    from System import Action

                    def _do() -> None:
                        try:
                            for ctrl in form.Controls:
                                if "WebView2" in str(ctrl.GetType().Name):
                                    core = ctrl.CoreWebView2
                                    if core is not None:
                                        core.Settings.IsZoomControlEnabled = True
                                        core.Settings.AreBrowserAcceleratorKeysEnabled = True
                                    if factor is not None:
                                        ctrl.ZoomFactor = max(0.6, min(2.0, float(factor)))
                                    result["ok"] = True
                                    break
                        except Exception as inner_err:
                            print(f"[WARN] zoom UI-thread error: {inner_err}", flush=True)

                    if getattr(form, "InvokeRequired", False):
                        form.Invoke(Action(_do))
                    else:
                        _do()
                    return result["ok"]
                except Exception as zerr:
                    print(f"[WARN] zoom apply failed: {zerr}", flush=True)
                    return False

            class DesktopApi:
                def set_zoom(self, factor: float) -> float:
                    clamped = round(max(0.6, min(2.0, float(factor))), 2)
                    _apply_webview_settings_and_zoom(clamped)
                    return clamped

                def get_zoom(self) -> float:
                    if not window_ref:
                        return 1.0
                    form = getattr(window_ref[0], "native", None)
                    if form is None:
                        return 1.0
                    val = {"z": 1.0}
                    try:
                        from System import Action

                        def _do() -> None:
                            for ctrl in form.Controls:
                                if "WebView2" in str(ctrl.GetType().Name):
                                    val["z"] = round(float(ctrl.ZoomFactor), 2)
                                    break

                        if getattr(form, "InvokeRequired", False):
                            form.Invoke(Action(_do))
                        else:
                            _do()
                    except Exception:
                        pass
                    return val["z"]

            window = webview.create_window(
                title="IPO Research Terminal — Blue / White / Black",
                url=url,
                width=1360,
                height=860,
                min_size=(860, 600),
                text_select=True,
                background_color="#0A0F1C",
                js_api=DesktopApi(),
            )
            window_ref.append(window)

            def _on_loaded() -> None:
                _apply_webview_settings_and_zoom(None)

            def _on_closed() -> None:
                nonlocal closed_normally
                closed_normally = True
                server.should_exit = True

            window.events.loaded += _on_loaded
            window.events.closed += _on_closed
            start_kwargs = {"gui": "edgechromium"} if sys.platform == "win32" else {}
            if ICON_PATH.exists():
                start_kwargs["icon"] = str(ICON_PATH)
            webview.start(**start_kwargs)
            closed_normally = True
        except Exception as webview_err:
            print(f"[WARN] pywebview unavailable ({webview_err}); falling back to app mode.", flush=True)
            if not closed_normally:
                _launch_browser_app_fallback(url, find_browser_executable)
    except Exception as exc:
        _show_error_dialog(str(exc))
        return 1
    finally:
        server.should_exit = True
        server_thread.join(timeout=6.0)
        print(f"[INFO] IPO Terminal server on port {port} stopped cleanly.", flush=True)

    return 0


if __name__ == "__main__":
    raise SystemExit(main())
