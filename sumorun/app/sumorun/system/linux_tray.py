# Copyright Efficiency Solutions LLC. Licensed under the PolyForm Shield License 1.0.0 (see LICENSE.md).
"""The icon in a Linux desktop's notification area: a StatusNotifierItem with its menu on the session bus, which KDE, and GNOME with its
AppIndicator extension, show. On a desktop without such an area SumoServe runs with no icon: opening it again shows its page.
"""
import os
import socket
import threading

from jeepney import DBusAddress, HeaderFields, MatchRule, MessageFlag, MessageType, message_bus, new_error, new_method_call
from jeepney import new_method_return, new_signal
from jeepney.io.blocking import open_dbus_connection
from PIL import Image

os.environ["PYSTRAY_BACKEND"] = "dummy"                     # its menus and its base class; none of its own icons
from pystray import Icon as BaseIcon  # noqa: E402

WATCHER = DBusAddress("/StatusNotifierWatcher", "org.kde.StatusNotifierWatcher", "org.kde.StatusNotifierWatcher")
ITEM = DBusAddress("/StatusNotifierItem", interface="org.kde.StatusNotifierItem")
MENU = DBusAddress("/MenuBar", interface="com.canonical.dbusmenu")
WATCHER_STARTS = MatchRule(type="signal", sender="org.freedesktop.DBus", interface="org.freedesktop.DBus", member="NameOwnerChanged")
WATCHER_STARTS.add_arg_condition(0, WATCHER.bus_name)


class Icon(BaseIcon):
    def __init__(self, *args, **kw):
        super().__init__(*args, **kw)
        self._bus = None
        self._sending = threading.Lock()
        self._stopped = threading.Event()
        self._menu_revision = 0

    # ------------------------------------------------ what the base class asks for
    def _run(self):
        try:
            self._bus = open_dbus_connection("SESSION")
            self._send(message_bus.AddMatch(WATCHER_STARTS))
        except (OSError, KeyError):                            # no desktop session
            self._bus = None
        self._mark_ready()
        while self._bus and not self._stopped.is_set():
            try:
                self._read(self._bus.receive())
            except OSError:                                    # _stop, or the desktop session ended
                break
        self._stopped.wait()

    def _stop(self):
        self._stopped.set()
        if self._bus:
            self._bus.sock.shutdown(socket.SHUT_RDWR)

    def _show(self):
        if self._bus:
            self._send(new_method_call(WATCHER, "RegisterStatusNotifierItem", "s", (self._bus.unique_name,)))

    def _hide(self):
        pass                                                   # it goes with the program

    def _update_icon(self):
        self._send(new_signal(ITEM, "NewIcon"))

    def _update_title(self):
        self._send(new_signal(ITEM, "NewToolTip"))

    def _update_menu(self):
        self._menu_revision += 1
        self._send(new_signal(MENU, "LayoutUpdated", "ui", (self._menu_revision, 0)))

    # ------------------------------------------------ the bus
    def _send(self, message):
        if not self._bus:
            return
        with self._sending:
            try:
                self._bus.send(message)
            except OSError:                                    # the desktop session ended
                pass

    def _read(self, message):
        fields = message.header.fields
        if message.header.message_type == MessageType.signal:
            if WATCHER_STARTS.matches(message) and message.body[2] and self.visible:
                self._show()
        elif message.header.message_type == MessageType.method_call:
            answer = self._answer(fields.get(HeaderFields.interface), fields[HeaderFields.member], fields[HeaderFields.path], message.body)
            if not message.header.flags & MessageFlag.no_reply_expected:
                self._send(new_method_return(message, *answer) if answer else
                           new_error(message, "org.freedesktop.DBus.Error.UnknownMethod"))

    def _answer(self, interface, member, path, body) -> tuple | None:
        """The reply's signature and values, None for a call it does not know."""
        if interface == "org.freedesktop.DBus.Properties":
            values = self._item() if path == ITEM.object_path else {"Version": ("u", 3), "Status": ("s", "normal")}
            if member == "GetAll":
                return "a{sv}", (values,)
            return ("v", (values[body[1]],)) if member == "Get" and body[1] in values else None
        if path == ITEM.object_path:
            if member == "Activate":
                self()
            return "", ()
        if path == MENU.object_path:
            return self._menu_answer(member, body)
        return None

    def _item(self) -> dict:
        image = self.icon.convert("RGBA")
        red, green, blue, alpha = image.split()
        pixels = Image.merge("RGBA", (alpha, red, green, blue)).tobytes()
        return {"Category": ("s", "ApplicationStatus"), "Id": ("s", self.name), "Title": ("s", self.title), "Status": ("s", "Active"),
                "IconName": ("s", ""), "IconPixmap": ("a(iiay)", [(*image.size, pixels)]),
                "ToolTip": ("(sa(iiay)ss)", ("", [], self.title, "")), "ItemIsMenu": ("b", False), "Menu": ("o", MENU.object_path)}

    def _menu_answer(self, member, body) -> tuple | None:
        items = [(i, {"label": ("s", item.text), "visible": ("b", item.visible)}) for i, item in enumerate(self.menu.items, 1)]
        if member == "GetLayout":
            rows = [("(ia{sv}av)", (i, shown, [])) for i, shown in items]
            return "u(ia{sv}av)", (self._menu_revision, (0, {"children-display": ("s", "submenu")}, rows))
        if member == "GetGroupProperties":
            return "a(ia{sv})", ([row for row in items if not body[0] or row[0] in body[0]],)
        if member == "AboutToShow":
            return "b", (False,)
        if member == "Event":
            self._clicked([body])
            return "", ()
        if member == "EventGroup":
            self._clicked(body[0])
            return "ai", ([],)
        return None

    def _clicked(self, events):
        for number, event, *_ in events:
            if event == "clicked" and number:
                self.menu.items[number - 1](self)
