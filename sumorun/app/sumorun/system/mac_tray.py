# Copyright Efficiency Solutions LLC. Licensed under the PolyForm Shield License 1.0.0 (see LICENSE.md).
"""The menu bar icon: pystray's, changed on the main thread (AppKit takes changes nowhere else) and sharp on every display.
A click on SumoServe while it runs starts no second one: macOS tells this one, and it shows its page."""
import io

import AppKit
import pystray
from PyObjCTools.AppHelper import callAfter

from .mac import PAGE

MARGIN = 2                       # points above and below the picture


class _Clicks(AppKit.NSObject):
    def applicationShouldHandleReopen_hasVisibleWindows_(self, app, visible):
        PAGE.set()
        return False


class Icon(pystray.Icon):
    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self._clicks = _Clicks.alloc().init()                  # the app keeps no hold on it
        self._app.setDelegate_(self._clicks)

    def _show(self):
        callAfter(super()._show)

    def _hide(self):
        callAfter(super()._hide)

    def _update_icon(self):
        callAfter(super()._update_icon)

    def _update_title(self):
        callAfter(super()._update_title)

    def _update_menu(self):
        callAfter(super()._update_menu)

    def _assert_image(self):
        png = io.BytesIO()
        self._icon.save(png, "png")
        image = AppKit.NSImage.alloc().initWithData_(png.getvalue())
        side = self._status_bar.thickness() - 2 * MARGIN
        image.setSize_((side, side))
        self._status_item.button().setImage_(image)
