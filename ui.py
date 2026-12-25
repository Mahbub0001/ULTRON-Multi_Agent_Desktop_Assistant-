"""
ui.py — Lightweight Desktop Bridge hosting the ULTRON React Enterprise Studio.

Replaces the legacy 6,500-line PyQt6 interface while preserving the exact
`JarvisUI` contract expected by `main.py`. The React + TypeScript frontend
(`frontend/dist`) is served locally by `dashboard.server.DashboardServer` on
port 8000 and opened in a clean native app window (Edge/Chrome `--app` mode
with browser fallback). All live audio levels, visemes, logs, approvals,
custom agents, workflows, and telemetry stream over `/ws/studio`.
"""
from __future__ import annotations

import os
import shutil
import subprocess
import sys
import threading
import time
import webbrowser
from pathlib import Path
from typing import Any, Callable, Optional

from core import confirm as confirm_gate
from core.secret_vault import SecretVault
from dashboard.api_routes import StudioHub
from dashboard.server import PORT, DashboardServer
from memory import config_manager

APP_VERSION = "MARK LIV v2.0.0"
APP_PROTOCOL = "LIV"
DEFAULT_UI_COLOR = "#00d4ff"


def _find_app_browser() -> Optional[str]:
    """Locate Edge or Chrome on Windows/macOS/Linux for clean chromeless --app mode."""
    candidates = [
        "msedge",
        "chrome",
        "google-chrome",
        "chromium",
        r"C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe",
        r"C:\Program Files\Microsoft\Edge\Application\msedge.exe",
        r"C:\Program Files\Google\Chrome\Application\chrome.exe",
        r"C:\Program Files (x86)\Google\Chrome\Application\chrome.exe",
    ]
    for c in candidates:
        found = shutil.which(c)
        if found:
            return found
        if Path(c).is_file():
            return c
    return None


class _RootShim:
    """Blocks the main thread cleanly while the local React Studio server runs."""

    def __init__(self, ui: "JarvisUI") -> None:
        self._ui = ui
        self._stop = threading.Event()

    def mainloop(self) -> None:
        self._ui.start_server()
        # Give uvicorn a moment to bind before launching the desktop app window.
        time.sleep(0.8)
        self._ui.open_window()
        try:
            while not self._stop.is_set():
                time.sleep(0.25)
        except KeyboardInterrupt:
            pass

    def quit(self) -> None:
        self._stop.set()

    def protocol(self, *_args: Any) -> None:
        pass


class JarvisUI:
    def __init__(self, face_path: str = "", size: Any = None) -> None:
        self._face_path = face_path
        self._hub = StudioHub()
        self.dashboard = DashboardServer(studio_hub=self._hub)
        self._server_thread: Optional[threading.Thread] = None
        self._server_started = False
        self._lock = threading.Lock()
        self.root = _RootShim(self)

        # Hook confirm gate directly into the React approval queue
        confirm_gate.set_queue_listener(
            lambda items: self._hub.emit({"type": "approvals", "items": items})
        )

    # ── server & native app window ──────────────────────────────────────────
    def start_server(self) -> None:
        with self._lock:
            if self._server_started:
                return
            self._server_started = True

        def _serve() -> None:
            import asyncio
            try:
                asyncio.run(self.dashboard.serve())
            except Exception as exc:
                print(f"[UI Bridge] Studio server stopped: {exc}")

        self._server_thread = threading.Thread(target=_serve, daemon=True, name="ultron-studio-server")
        self._server_thread.start()

    def local_url(self) -> str:
        proto = "https" if self.dashboard._ssl_enabled() else "http"
        return f"{proto}://127.0.0.1:{PORT}"

    def open_window(self) -> None:
        if os.environ.get("ULTRON_NO_BROWSER") == "1":
            return
        url = self.local_url()
        browser = _find_app_browser()
        if browser:
            try:
                kwargs: dict[str, Any] = {}
                if sys.platform == "win32":
                    kwargs["creationflags"] = subprocess.CREATE_NO_WINDOW
                subprocess.Popen(
                    [browser, f"--app={url}", "--window-size=1320,820"],
                    stdout=subprocess.DEVNULL,
                    stderr=subprocess.DEVNULL,
                    **kwargs,
                )
                return
            except Exception:
                pass
        try:
            webbrowser.open(url)
        except Exception:
            print(f"[UI Bridge] Open ULTRON Studio at: {url}")

    # ── callback bindings expected by main.py ───────────────────────────────
    def _get_cb(self, name: str):
        return self._hub.callbacks.get(name)

    def _set_cb(self, name: str, cb):
        self._hub.callbacks[name] = cb

    @property
    def on_text_command(self):
        return self._get_cb("on_text_command")

    @on_text_command.setter
    def on_text_command(self, cb):
        self._set_cb("on_text_command", cb)

    @property
    def on_remote_clicked(self):
        return self._get_cb("on_remote_clicked")

    @on_remote_clicked.setter
    def on_remote_clicked(self, cb):
        self._set_cb("on_remote_clicked", cb)

    @property
    def on_interrupt(self):
        return self._get_cb("on_interrupt")

    @on_interrupt.setter
    def on_interrupt(self, cb):
        self._set_cb("on_interrupt", cb)

    @property
    def on_voice_change(self):
        return self._get_cb("on_voice_change")

    @on_voice_change.setter
    def on_voice_change(self, cb):
        self._set_cb("on_voice_change", cb)

    @property
    def on_audio_device_change(self):
        return self._get_cb("on_audio_device_change")

    @on_audio_device_change.setter
    def on_audio_device_change(self, cb):
        self._set_cb("on_audio_device_change", cb)

    @property
    def get_plugins(self):
        return self._get_cb("get_plugins")

    @get_plugins.setter
    def get_plugins(self, cb):
        self._set_cb("get_plugins", cb)

    @property
    def get_plugin_settings(self):
        return self._get_cb("get_plugin_settings")

    @get_plugin_settings.setter
    def get_plugin_settings(self, cb):
        self._set_cb("get_plugin_settings", cb)

    @property
    def request_say(self):
        return self._get_cb("request_say")

    @request_say.setter
    def request_say(self, cb):
        self._set_cb("request_say", cb)

    @property
    def wake_is_ready(self):
        return self._get_cb("wake_is_ready")

    @wake_is_ready.setter
    def wake_is_ready(self, cb):
        self._set_cb("wake_is_ready", cb)

    @property
    def wake_get_state(self):
        return self._get_cb("wake_get_state")

    @wake_get_state.setter
    def wake_get_state(self, cb):
        self._set_cb("wake_get_state", cb)

    @property
    def on_wake_toggle(self):
        return self._get_cb("on_wake_toggle")

    @on_wake_toggle.setter
    def on_wake_toggle(self, cb):
        self._set_cb("on_wake_toggle", cb)

    @property
    def on_wake_manual(self):
        return self._get_cb("on_wake_manual")

    @on_wake_manual.setter
    def on_wake_manual(self, cb):
        self._set_cb("on_wake_manual", cb)

    @property
    def on_wake_install(self):
        return self._get_cb("on_wake_install")

    @on_wake_install.setter
    def on_wake_install(self, cb):
        self._set_cb("on_wake_install", cb)

    @property
    def ptt_hold(self):
        return self._get_cb("ptt_hold")

    @ptt_hold.setter
    def ptt_hold(self, cb):
        self._set_cb("ptt_hold", cb)

    @property
    def on_push_to_talk(self):
        return self._get_cb("on_push_to_talk")

    @on_push_to_talk.setter
    def on_push_to_talk(self, cb):
        self._set_cb("on_push_to_talk", cb)

    # ── live state methods expected by main.py ──────────────────────────────
    @property
    def muted(self) -> bool:
        return self._hub.muted

    @muted.setter
    def muted(self, v: bool) -> None:
        self._hub.muted = bool(v)
        self._hub.emit({"type": "state", "state": self._hub.state, "speaking": self._hub.speaking, "muted": self._hub.muted})

    @property
    def current_file(self) -> Optional[str]:
        return None

    @property
    def assistant_name(self) -> str:
        return config_manager.get_assistant_name()

    def set_audio_level(self, level: float) -> None:
        self._hub.audio_level = max(0.0, min(1.0, float(level)))

    def push_visemes(self, frames, hop: float, at: float) -> None:
        try:
            if frames:
                _lvl, op, wd = frames[-1]
                self._hub.viseme_open = max(0.0, min(1.0, float(op)))
                self._hub.viseme_wide = max(-1.0, min(1.0, float(wd)))
        except Exception:
            pass

    def glance(self, dx: float, dy: float, hold: float = 1.1) -> None:
        pass

    def set_state(self, state: str) -> None:
        self._hub.set_state(state)

    def write_log(self, text: str) -> None:
        self._hub.add_log(text)

    def start_speaking(self) -> None:
        self.set_state("SPEAKING")

    def stop_speaking(self) -> None:
        if not self.muted:
            self.set_state("LISTENING")

    def show_confirm(self, title: str, detail: str) -> None:
        self._hub.emit({"type": "approvals", "items": confirm_gate.list_pending()})

    def hide_confirm(self) -> None:
        self._hub.emit({"type": "approvals", "items": confirm_gate.list_pending()})

    def notify_phone_connected(self) -> None:
        self.write_log("SYS: Phone remote connected.")

    def wait_for_api_key(self) -> None:
        vault = SecretVault.get_instance()
        while True:
            if vault.get("gemini") or config_manager.is_configured():
                self._hub.reconfig_needed = False
                return
            self._hub.reconfig_needed = True
            time.sleep(0.5)

    def prompt_reconfig(self) -> None:
        self._hub.reconfig_needed = True
        self.write_log("ERR: Gemini API key required. Add it under Providers & Keys in the React UI.")

    def show_content(self, title: str, text: str) -> None:
        self._hub.content = {"title": str(title)[:80], "text": str(text)[:6000]}
        self._hub.emit({"type": "content", "content": self._hub.content})

    def show_quiz(self, topic: str, questions, grade=None) -> None:
        self._hub.quiz = {"topic": str(topic or ""), "questions": list(questions or [])}
        self._hub.emit({"type": "quiz", "quiz": self._hub.quiz})

    def hide_quiz(self) -> None:
        self._hub.quiz = None
        self._hub.emit({"type": "quiz", "quiz": None})

    def show_review(self, title: str, summary: str, findings, unclear=None) -> None:
        self._hub.review = {
            "title": str(title or ""),
            "summary": str(summary or ""),
            "findings": list(findings or []),
            "unclear": list(unclear or []),
        }
        self._hub.emit({"type": "review", "review": self._hub.review})

    def show_camera_frame(self, img_bytes: bytes) -> None:
        pass

    def start_camera_stream(self) -> None:
        pass

    def stop_camera_stream(self) -> None:
        pass
