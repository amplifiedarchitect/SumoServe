# Copyright Efficiency Solutions LLC. Licensed under the PolyForm Shield License 1.0.0 (see LICENSE.md).
"""The notification-area icon while SumoServe runs. Left click opens the page; right click: Open SumoServe, Restart to
update (when one is downloaded; the icon then has a dot), Stop SumoServe. Its tooltip says what runs. It never shows a notification, a balloon, a popup or a sound."""
import sys
import threading

from PIL import Image, ImageDraw

from . import PRODUCT, paths, updates

if sys.platform == "win32":
    from pystray import Icon
elif sys.platform == "darwin":
    from .system.mac_tray import Icon
else:
    from .system.linux_tray import Icon
from pystray import Menu, MenuItem  # noqa: E402  after linux_tray, which chooses pystray's part

PHASE_WORDS = {
    "setup": "is setting up", "starting": "is starting", "loading": "is loading the model",
    "restarting": "is restarting", "updating": "is updating", "stopping": "is stopping", "stopped": "has stopped", "error": "has a problem",
}


def _ctx_words(n) -> str:
    if not n:
        return ""
    return f"{n // (1024 * 1024)}M context" if n >= 1024 * 1024 else f"{n // 1024}K context"


class Tray:
    def __init__(self, host):
        self.host = host
        img = Image.open(paths.TRAY_PNG) if paths.TRAY_PNG.is_file() else Image.new("RGBA", (64, 64), (91, 155, 255, 255))
        self.plain, self.ready = img, ""
        menu = Menu(
            MenuItem(f"Open {PRODUCT}", self.open, default=True),
            MenuItem("Restart to update", self.update, visible=lambda item: bool(self.ready)),
            MenuItem(f"Stop {PRODUCT}", self.stop),
        )
        self.icon = Icon("sumo-run", img, self.tooltip(), menu)
        self._last = ""

    def tooltip(self) -> str:
        h = self.host
        if h.phase == "ready":
            model = "Qwen4-35B-A3B" if (h.health.get("model") or "").startswith("qwen4") else (h.health.get("model") or "")
            parts = [f"{PRODUCT} is running", model, _ctx_words(h.health.get("max_context"))]
            if h.health.get("no_model"):
                parts = [f"{PRODUCT} is running", "no model connected"]
            elif h.health and not h.health.get("loaded"):
                parts.append("model unloaded until the next message")
            return " · ".join(p for p in parts if p)[:127]
        return f"{PRODUCT} {PHASE_WORDS.get(h.phase, h.phase)}"[:127]

    def _dotted(self) -> Image.Image:
        img = self.plain.convert("RGBA").copy()
        w, r = img.width, img.width * 3 // 16
        ImageDraw.Draw(img).ellipse((w - 2 * r - 1, 1, w - 1, 2 * r + 1), fill=(16, 185, 129, 255))
        return img

    def refresh(self):
        ready = updates.tray_ready() if self.host.phase == "ready" else self.ready
        if ready != self.ready:
            self.ready = ready
            try:
                self.icon.icon = self._dotted() if ready else self.plain
                self.icon.update_menu()
            except Exception:  # noqa: BLE001 - the dot never stops the app
                pass
        t = self.tooltip()
        if t != self._last:
            self._last = t
            try:
                self.icon.title = t
            except Exception:  # noqa: BLE001 - a tooltip never stops the app
                pass

    def open(self, icon=None, item=None):
        threading.Thread(target=self.host.open_page, daemon=True).start()

    def update(self, icon=None, item=None):
        threading.Thread(target=self.host.restart_to_update, daemon=True).start()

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
