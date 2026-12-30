# Copyright Efficiency Solutions LLC. Licensed under the PolyForm Shield License 1.0.0 (see LICENSE.md).
"""The page of the first start, on SumoServe's own port while the server cannot run yet: it shows the PC check, asks
where the model comes from when the installer did not say, and shows the files being checked and prepared. When
setup is done the host stops this and starts the server on the same port; the page then loads the real one.

    GET  /                the setup page          GET /health   {"service": "sumo-run", "setup": true}
    GET  /setup/status    the progress           POST /setup/start {"source": "folder"|"download", "folder": ..., "model": id}
    POST /setup/skip      no model now: SumoServe starts without one
    POST /setup/retry     after the server kept stopping: start it again (the failure page's Try again);
                          {"reset": true} first puts the server's settings back to their defaults
    POST /setup/pick-folder  {"start": folder, "title": ...}: the system's folder window on this computer (the page's
                          Browse buttons) -> {"path": folder} or {"path": null} when cancelled; 409 while one is open
    GET  /web/...         the server's own styles, fonts and pictures (read-only)
"""
import json
import mimetypes
import socketserver
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

from . import SERVICE, __version__, models, paths, settings, switch, system

HERE = Path(__file__).resolve().parent


def _web():
    return paths.SERVER_DIR / "serve" / "web"


def web_file(path: str) -> tuple[bytes, str] | None:
    """A page's own file (its styles, pictures, and the font that tokens.css asks for as ../fonts/), and its kind."""
    if not path.startswith(("/web/", "/fonts/")):
        return None
    root = _web().resolve()
    f = (root / path.removeprefix("/web/").lstrip("/")).resolve()
    if root not in f.parents or not f.is_file():
        return None
    return f.read_bytes(), mimetypes.guess_type(f.name)[0] or "application/octet-stream"


def _handler(setup, on_retry=None):
    class H(BaseHTTPRequestHandler):
        def log_message(self, *a):
            pass

        def _send(self, code, body: bytes, ctype="application/json"):
            self.send_response(code)
            self.send_header("Content-Type", ctype)
            self.send_header("Content-Length", str(len(body)))
            self.send_header("Cache-Control", "no-store")
            self.send_header("X-Content-Type-Options", "nosniff")
            self.end_headers()
            self.wfile.write(body)

        def _json(self, code, obj):
            self._send(code, json.dumps(obj).encode())

        def do_GET(self):
            path = self.path.split("?")[0]
            if path in ("/", "/index.html"):
                return self._send(200, (HERE / "web" / "setup.html").read_bytes(), "text/html; charset=utf-8")
            if path in ("/health", "/api/health"):
                return self._json(200, {"status": "setup", "service": SERVICE, "setup": True, "loaded": False})
            if path == "/setup/status":
                snap = setup.snapshot()
                info = settings.setup_info()
                snap["choice"] = {"source": info.get("model_source"), "folder": info.get("model_folder") or "",
                                  "model": info.get("model") or models.first(), "model_dir": str(switch.own_folders(info)[0])}
                snap["version"] = __version__
                return self._json(200, snap)
            if found := web_file(path):
                return self._send(200, *found)
            self._json(404, {"error": {"message": "not found"}})

        def do_POST(self):
            n = int(self.headers.get("Content-Length") or 0)
            body = self.rfile.read(n) if n else b""
            origin = (self.headers.get("Origin") or "").rstrip("/")
            if origin and origin.split("://", 1)[-1] != self.headers.get("Host", ""):
                return self._json(403, {"error": {"message": "only from SumoServe's own page"}})
            if not self.headers.get("Content-Type", "").startswith("application/json"):
                return self._json(415, {"error": {"message": "send application/json"}})
            if self.path.split("?")[0] == "/setup/start":
                try:
                    req = json.loads(body or b"{}")
                except ValueError:
                    return self._json(400, {"error": {"message": "bad JSON"}})
                src = req.get("source")
                if src not in ("folder", "download", None):
                    return self._json(400, {"error": {"message": "source: folder or download"}})
                folder = str(req.get("folder") or "").strip().strip('"')
                if src == "folder" and not folder:
                    return self._json(400, {"error": {"message": "Enter the folder that contains the model files."}})
                try:
                    if src == "download" and folder:
                        folder = str(switch.usable_folder(folder))
                except ValueError as e:
                    return self._json(400, {"error": {"message": str(e)}})
                setup.start(src or "", folder, str(req.get("model") or ""))
                return self._json(202, {"started": True})
            if self.path.split("?")[0] == "/setup/skip":
                if not setup.skip():
                    return self._json(409, {"error": {"message": "SumoServe is preparing the model. This step can't be skipped."}})
                return self._json(202, {"skipped": True})
            if self.path.split("?")[0] == "/setup/pick-folder":
                try:
                    req = json.loads(body or b"{}")
                except ValueError:
                    return self._json(400, {"error": {"message": "bad JSON"}})
                title = str(req.get("title") or "Choose a folder")[:120]
                try:
                    chosen = system.pick_folder(title, str(req.get("start") or ""))
                except RuntimeError:
                    return self._json(409, {"error": {"message": "A folder dialog is already open."}})
                except OSError as e:
                    return self._json(500, {"error": {"message": str(e)}})
                return self._json(200, {"path": chosen})
            if self.path.split("?")[0] == "/setup/retry" and on_retry is not None:
                try:
                    reset = bool(json.loads(body or b"{}").get("reset"))
                except (ValueError, AttributeError):
                    reset = False
                if reset:
                    settings.reset_server_settings()
                self._json(202, {"retrying": True, "reset": reset})
                on_retry()
                return
            self._json(404, {"error": {"message": "not found"}})
    return H


class Server(ThreadingHTTPServer):
    def server_bind(self):
        # http.server's own also asks for the computer's network name, which can take 35 s on a Mac
        socketserver.TCPServer.server_bind(self)
        self.server_name, self.server_port = self.server_address[:2]


def start(port: int, setup, on_retry=None) -> Server:
    srv = Server(("127.0.0.1", port), _handler(setup, on_retry))
    threading.Thread(target=srv.serve_forever, daemon=True, name="sumorun-setup-page").start()
    return srv


def stop(srv) -> None:
    if srv is not None:
        srv.shutdown()
        srv.server_close()
