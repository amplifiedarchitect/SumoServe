# Copyright Efficiency Solutions LLC. Licensed under the PolyForm Shield License 1.0.0 (see LICENSE.md).
"""The page's way in on Windows and macOS: an address of its own (127.0.0.1, any free port) that answers from the first moment. While
the server starts it says so; as soon as the page's own address answers, it leads there, in the same tab. It also knows
whether the page that was opened has arrived, so that more clicks open no second one.

    GET /          on to the page, or the start page        GET /status    what SumoServe does now, and where to go
    GET /web/...   the server's own styles and pictures
"""
import json
import threading
import time
from http.server import BaseHTTPRequestHandler
from pathlib import Path

from . import setup_server

MARK = "\u200b"                 # in the title of SumoServe's own pages on this PC, and in no other: how their tab is found
ARRIVES = 60.0                  # a browser that has not asked for the page after this long is not going to
SETTLES = 3.0                   # from its first request until its tab has its title
PAGE = Path(__file__).resolve().parent / "web" / "starting.html"


class Front(setup_server.Server):
    daemon_threads = True

    def __init__(self, host):
        self.host = host
        self.asked = self.arrived = self.seen = None           # monotonic times
        super().__init__(("127.0.0.1", 0), _Page)

    def opening(self) -> str:
        """The address to open, now."""
        self.asked, self.arrived = time.monotonic(), None
        return f"http://127.0.0.1:{self.server_port}/"

    def on_its_way(self) -> bool:
        if self.asked is None:
            return False
        if self.arrived is None:
            return time.monotonic() - self.asked < ARRIVES
        return time.monotonic() - self.arrived < SETTLES

    def watched(self) -> bool:
        """The start page is open in a tab."""
        return self.seen is not None and time.monotonic() - self.seen < 5


class _Page(BaseHTTPRequestHandler):
    def log_message(self, *a):
        pass

    def _send(self, code: int, body: bytes = b"", kind: str = "text/plain", **headers) -> None:
        self.send_response(code)
        for k, v in {"Content-Type": kind, "Content-Length": len(body), "Cache-Control": "no-store",
                     "X-Content-Type-Options": "nosniff", **headers}.items():
            self.send_header(k, str(v))
        self.end_headers()
        self.wfile.write(body)

    def do_GET(self):
        front, host, path = self.server, self.server.host, self.path.split("?")[0]
        if path == "/":
            front.arrived = front.seen = time.monotonic()
            if host.answers():
                return self._send(302, Location=host.url())
            return self._send(200, PAGE.read_bytes(), "text/html; charset=utf-8")
        if path == "/status":
            front.seen = time.monotonic()
            return self._send(200, json.dumps({"phase": host.phase, "detail": host.detail,
                                               "url": host.url(),
                                               "go": host.answers()}).encode(), "application/json")
        if found := setup_server.web_file(path):
            return self._send(200, *found)
        self._send(404)


def start(host) -> Front:
    front = Front(host)
    threading.Thread(target=front.serve_forever, daemon=True, name="sumorun-front").start()
    return front
