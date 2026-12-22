# Copyright Efficiency Solutions LLC. Licensed under the PolyForm Shield License 1.0.0 (see LICENSE.md).
"""The notification-area icon while SumoServe runs. Left click opens the page; right click: Open SumoServe, Stop Sumo
Run. Its tooltip says what runs. It never shows a notification, a balloon, a popup or a sound."""
import threading

import pystray
from PIL import Image

from . import PRODUCT, paths

PHASE_WORDS = {
    "setup": "is setting up", "starting": "is starting", "loading": "is loading the model",
    "restarting": "is restarting", "stopping": "is stopping", "stopped": "has stopped", "error": "has a problem",
}


def _ctx_words(n) -> str:
    if not n:
        return ""
    return f"{n // (1024 * 1024)}M context" if n >= 1024 * 1024 else f"{n // 1024}K context"


class Tray:
    def __init__(self, host):
        self.host = host
        img = Image.open(paths.TRAY_PNG) if paths.TRAY_PNG.is_file() else Image.new("RGBA", (64, 64), (91, 155, 255, 255))
        menu = pystray.Menu(
            pystray.MenuItem(f"Open {PRODUCT}", self.open, default=True),
            pystray.MenuItem(f"Stop {PRODUCT}", self.stop),
        )
        self.icon = pystray.Icon("sumo-run", img, self.tooltip(), menu)
        self._last = ""

    def tooltip(self) -> str:
        h = self.host
        if h.phase == "ready":
            model = "Qwen4-35B-A3B" if (h.health.get("model") or "").startswith("qwen4") else (h.health.get("model") or "")
            parts = [f"{PRODUCT} is running", model, _ctx_words(h.health.get("max_context"))]
            if h.health and not h.health.get("loaded"):
                parts.append("model unloaded until the next message")
            return " · ".join(p for p in parts if p)[:127]
        return f"{PRODUCT} {PHASE_WORDS.get(h.phase, h.phase)}"[:127]

    def refresh(self):
        t = self.tooltip()
        if t != self._last:
            self._last = t
            try:
                self.icon.title = t
            except Exception:  # noqa: BLE001 - a tooltip never stops the app
                pass

    def open(self, icon=None, item=None):
        threading.Thread(target=self.host.open_page, daemon=True).start()

    def stop(self, icon=None, item=None):
        def run():
            self.host.stop()
            self.icon.stop()
        threading.Thread(target=run, daemon=True, name="sumorun-stop").start()

    def run(self, on_ready):
        def setup(icon):
            icon.visible = True
            try:
                self.host.tray_hwnd = int(icon._hwnd or 0)
            except Exception:  # noqa: BLE001
                pass
            on_ready()
        self.icon.run(setup=setup)
