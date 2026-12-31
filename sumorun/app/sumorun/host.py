# Copyright Efficiency Solutions LLC. Licensed under the PolyForm Shield License 1.0.0 (see LICENSE.md).
"""The host: runs the server in the background (no window), restarts it when the page asks ("Save and restart
server": the server exits with RESTART_CODE and the host starts it again with the new settings), and stops it
cleanly from the tray. Its live state goes to DATA_DIR\\run\\state.json."""
import json
import os
import secrets
import subprocess
import sys
import threading
import time
import urllib.error
import urllib.request

from . import SERVICE, components, front, models, paths, runcfg, settings, setup_flow, switch, system, updates

RESTART_CODE = 75


def log(*a):
    paths.LOGS.mkdir(parents=True, exist_ok=True)
    with open(paths.LOGS / "app.log", "a", encoding="utf-8") as f:
        f.write(time.strftime("%Y-%m-%d %H:%M:%S ") + " ".join(str(x) for x in a) + "\n")


def http(method: str, url: str, body: dict | None = None, headers: dict | None = None, timeout: float = 3.0):
    data = json.dumps(body).encode() if body is not None else (b"" if method == "POST" else None)
    req = urllib.request.Request(url, data=data, method=method,
                                 headers={"Content-Type": "application/json", **(headers or {})})
    with urllib.request.urlopen(req, timeout=timeout) as r:
        raw = r.read()
        return r.status, (json.loads(raw) if raw[:1] in (b"{", b"[") else raw)


def health(port: int, timeout: float = 1.5) -> dict | None:
    try:
        _, d = http("GET", f"http://127.0.0.1:{port}/health", timeout=timeout)
        return d if isinstance(d, dict) else None
    except (OSError, ValueError, urllib.error.URLError):
        return None


class Host:
    def __init__(self, on_change=None):
        self.on_change = on_change or (lambda: None)
        self.phase = "starting"
        self.detail = ""
        self.proc = None
        self.port = int(settings.load()["values"]["port"])
        self.token = secrets.token_urlsafe(24)
        self.stopping = False
        self.setup = setup_flow.Setup()
        self.setup_server = None
        self.health = {}
        self.crashes = []
        self.tray_hwnd = 0
        self.opened = []                       # pages opened (tests read this from state.json)
        self.front = None                      # front.py, not on Linux
        self._lock = threading.Lock()
        self._page = threading.Lock()

    # ------------------------------------------------------------------ state
    def set_phase(self, phase: str, detail: str = ""):
        self.phase, self.detail = phase, detail
        self.write_state()
        self.on_change()

    def write_state(self):
        st = {"pid": os.getpid(), "server_pid": self.proc.pid if self.proc else None, "port": self.port,
              "phase": self.phase, "detail": self.detail, "tray_hwnd": self.tray_hwnd, "opened": self.opened[-5:],
              "front": self.front.server_port if self.front is not None else None,
              "model": self.health.get("model"), "loaded": self.health.get("loaded"),
              "max_context": self.health.get("max_context"), "at": time.time()}
        try:
            paths.put(paths.STATE, json.dumps(st))
        except OSError:
            pass

    def url(self) -> str:
        return f"http://127.0.0.1:{self.port}/"

    def answers(self) -> bool:
        """The page's own address answers now."""
        p = self.proc
        return self.setup_server is not None or (self.phase in ("loading", "ready") and p is not None and p.poll() is None)

    def open_front(self) -> None:
        if system.NAME == "Linux":
            return
        try:
            self.front = front.start(self)
        except OSError as e:                                 # without it the page opens when the server answers
            log("the start page has no address:", repr(e))

    def show_page(self) -> None:
        """The person asked for the page. One that is on its way or open is enough: it comes to the front."""
        with self._page:
            f = self.front
            if f is not None and (f.on_its_way() or ((self.answers() or f.watched()) and system.show_tab(front.MARK))):
                return
            self.open_page()

    def open_page(self):
        u = self.url()
        self.opened.append({"url": u, "at": time.time()})
        self.write_state()
        log("open page", u)
        if os.environ.get("SUMORUN_NO_BROWSER") == "1":      # tests: nothing opens on anyone's screen
            if self.front is not None:
                self.front.opening()
            return
        try:
            system.open_url(self.front.opening() if self.front is not None else u)
        except (OSError, subprocess.SubprocessError) as e:
            log("could not open the browser:", e)
            if sys.stdout and sys.stdout.isatty():
                print(f"SumoServe is at {u}", flush=True)

    # ------------------------------------------------------------------ the loop
    def run(self, open_when_ready: bool):
        try:
            self._run(open_when_ready)
        except Exception as e:  # noqa: BLE001
            log("host error:", repr(e))
            self.set_phase("error", str(e))

    def _setup_phase(self, open_when_ready: bool, words: str) -> bool:
        """The setup page until the model is ready (first start, or another model chosen). False when
        stopped."""
        from . import setup_server
        self.set_phase("setup", words)
        self.setup_server = setup_server.start(self.port, self.setup)
        self.setup.start()          # checks the PC, then asks where the model comes from unless that is known
        if open_when_ready:
            self.open_page()
        while not self.stopping and not self.setup.snapshot()["done"]:
            time.sleep(0.5)
        setup_server.stop(self.setup_server)
        self.setup_server = None
        return not self.stopping

    def _remove(self) -> None:
        """Between two servers: the model in use was removed on the page; no engine holds its files now."""
        try:
            for got in switch.finish_removal():
                log(f"removed {got['id']}: {got['files']} files, {got['freed_gb']} GB freed")
        except OSError as e:
            log("remove: not finished, tried again at the next start:", repr(e))

    def _components(self) -> None:
        """Between two servers: what was downloaded comes into use, and this app reads that server folder's families."""
        for what in components.apply() if updates.swaps() else ():
            log("component in use:", what)
        paths.SERVER_DIR = components.server_dir()
        try:
            models.load()
        except Exception as e:  # noqa: BLE001 - whatever is wrong in it, the version before goes on
            if not components.roll_back(repr(e), also="server"):
                raise
            log("server component not used:", repr(e))
            paths.SERVER_DIR = components.server_dir()
            models.load()

    def _run(self, open_when_ready: bool):
        paths.ensure_data_dirs()
        self.write_state()                         # the last run's word is not this one's
        if self.front is not None and open_when_ready and settings.load()["values"].get("open_page_on_start", True):
            self.show_page()                       # at once: it says that SumoServe is starting, then becomes the page
            open_when_ready = False
        updates.after_start()
        self._remove()                             # a removal the last run did not finish
        self._components()
        load = True
        if not (setup_flow.ready() or setup_flow.later()):
            if not self._setup_phase(open_when_ready, "First start: setting up"):
                return self.set_phase("stopped")
            open_when_ready = False
        while not self.stopping:
            rc = self._serve_once(open_when_ready, load)
            open_when_ready, loads, load = False, load, True
            if self.stopping:
                break
            if rc == updates.UPDATE_CODE:
                self._update()
                continue
            if rc == components.SWAP_CODE:         # the model was not loaded, and stays so
                log("the server starts again with other components")
                load = False
                self.set_phase("restarting", "Starting the server")
                continue
            if rc == RESTART_CODE:
                log("restart asked by the page")
                self._remove()
                self._components()
                if not (setup_flow.ready() or setup_flow.later()):   # another model chosen, or a check asked: the setup page does it
                    self.setup = setup_flow.Setup()
                    if not self._setup_phase(False, "Setting up the model"):
                        break
                self.set_phase("restarting", "Starting the server with the new settings")
                continue
            if components.on_trial("server"):
                log("server component not used:", components.roll_back(f"the server ended with {rc}"))
                load = loads
                self.set_phase("restarting", "Starting the server")
                continue
            self.crashes = [t for t in self.crashes if time.time() - t < 300] + [time.time()]
            if len(self.crashes) >= 3:
                self._failed(f"The server stopped three times in 5 minutes (exit code {rc}).", open_when_ready)
                self.crashes = []
                continue
            log(f"server ended (exit {rc}); starting it again")
            self.set_phase("restarting", f"The server stopped (exit {rc}); starting it again")
            time.sleep(2)
        self.set_phase("stopped")

    def _update(self) -> None:
        """The setup of a downloaded update, silent: it stops this app, replaces it and starts it again. When it ends
        without that, this version goes on and the page says why."""
        try:
            proc = updates.install()
        except (OSError, ValueError) as e:
            log("update not started:", e)
            return updates.install_failed(str(e))
        log("update: the setup runs", proc.pid)
        self.set_phase("updating", "Installing the update")
        while not self.stopping and proc.poll() is None:
            time.sleep(0.5)
        for _ in range(20):                        # the setup's own copy goes on after its first process ends
            if self.stopping:
                return
            time.sleep(0.5)
        log("update: the setup ended with", proc.returncode)
        updates.install_failed(f"The setup ended with code {proc.returncode}.")
        self.set_phase("restarting", "Starting the server")

    def restart_to_update(self) -> None:
        """The tray's item: the same request the page makes."""
        try:
            http("POST", f"http://127.0.0.1:{self.port}/sumorun/updates/restart", body={},
                 headers={"X-SumoServe-Host": self.token}, timeout=5)
        except (OSError, ValueError) as e:
            log("restart to update:", repr(e))

    def _failed(self, message: str, open_page: bool) -> None:
        """The server keeps stopping: the port shows why (the end of its log) with Try again, until the person
        retries or stops SumoServe. Never a dead port with no word."""
        from . import setup_server
        self.set_phase("error", message)
        log("server failed:", message)
        try:
            lines = (paths.LOGS / "server.log").read_text(encoding="utf-8", errors="replace").splitlines()
            start = max((i for i, ln in enumerate(lines) if ln.startswith("==== ")), default=-1) + 1
            tail = [ln.replace("[sumoserve] ", "") for ln in lines[start:] if ln.strip()][-8:]
        except OSError:
            tail = []
        retry = threading.Event()
        self.setup.set(failed={"message": message, "tail": tail, "log": str(paths.LOGS / "server.log"), "at": time.time()})
        try:
            self.setup_server = setup_server.start(self.port, self.setup, on_retry=retry.set)
        except OSError as e:
            log("the failure page cannot use the port:", repr(e))
        if open_page:
            self.open_page()
        while not self.stopping and not retry.wait(0.5):
            pass
        setup_server.stop(self.setup_server)
        self.setup_server = None
        self.setup.set(failed=None)
        if not self.stopping:
            log("try again asked from the page")
            self.set_phase("restarting", "Trying again")

    def _serve_once(self, open_when_ready: bool, load: bool = True) -> int:
        self._components()
        vals = settings.load()["values"]
        self.port = int(vals["port"])
        argv, env = runcfg.write()
        # SUMOSERVE_* settings left on the PC never reach the server: only SumoServe's own do
        env = {**{k: v for k, v in os.environ.items() if not k.upper().startswith("SUMOSERVE_")}, **system.server_env(), **env,
               "SUMORUN_HOST_TOKEN": self.token}
        py = paths.server_python()
        cmd = [str(py), "-E", "-s", "-u", str(paths.SERVER_DIR / "serve" / "server.py"), *argv]
        if self.phase != "restarting":
            self.set_phase("starting", "Starting the server")
        log("start:", " ".join(a if " " not in a else f'"{a}"' for a in cmd))
        out = open(paths.LOGS / "server.log", "ab")
        out.write(f"\n==== {time.strftime('%Y-%m-%d %H:%M:%S')} start\n".encode())
        out.flush()
        self.proc = subprocess.Popen(cmd, cwd=paths.SERVER_DIR, env=env, stdin=subprocess.DEVNULL, stdout=out,
                                     stderr=subprocess.STDOUT, **system.CHILD)
        self.write_state()
        loaded_once = False
        t0 = time.time()
        while self.proc.poll() is None:
            h = health(self.port)
            if h and h.get("service") == SERVICE:
                self.health = h
                if self.phase in ("starting", "restarting"):
                    if load and vals["load_on_start"] and not h.get("loaded") and not h.get("no_model"):
                        self.set_phase("loading", "Loading the model")
                        self._load(vals)
                    else:
                        self.set_phase("ready")
                    if open_when_ready and vals.get("open_page_on_start", True):
                        self.open_page()
                        open_when_ready = False
                elif self.phase == "loading" and (h.get("loaded") or h.get("stopped")):
                    loaded_once = bool(h.get("loaded"))
                    self.set_phase("ready")
                elif self.phase == "ready":
                    self.write_state()
                    self.on_change()
            elif self.phase in ("starting", "restarting") and time.time() - t0 > 180:
                log("the server did not respond within 3 minutes")
                if components.on_trial("server"):
                    system.end_tree(self.proc)
            time.sleep(1.0 if self.phase != "ready" else 5.0)
        out.close()
        rc = self.proc.returncode
        log(f"server exit {rc}" + (" (after the model loaded)" if loaded_once else ""))
        self.proc = None
        self.health = {}
        return rc

    def _load(self, vals: dict):
        hdr = {"Authorization": f"Bearer {vals['api_key'].split(',')[0]}"} if vals.get("api_key") else {}
        try:
            http("POST", f"http://127.0.0.1:{self.port}/load", headers=hdr, timeout=5)
        except (OSError, ValueError) as e:            # the load runs on; /health tells when it is done
            log("load request:", repr(e))

    # ------------------------------------------------------------------ stop
    def stop(self, timeout: float = 45.0):
        """Stop the server cleanly (it gives the engine its QUIT), else end its process tree."""
        with self._lock:
            if self.stopping:
                return
            self.stopping = True
        self.set_phase("stopping", "Stopping SumoServe")
        self.setup._stop = True
        p = self.proc
        if p is not None and p.poll() is None:
            try:
                http("POST", f"http://127.0.0.1:{self.port}/sumorun/stop",
                     headers={"X-SumoServe-Host": self.token}, timeout=5)
            except (OSError, ValueError) as e:
                log("clean stop request failed:", repr(e))
            try:
                p.wait(timeout)
            except subprocess.TimeoutExpired:
                log("the server did not stop in time: ending its process tree")
                system.end_tree(p)
                try:
                    p.wait(15)
                except subprocess.TimeoutExpired:
                    pass
        if self.setup_server is not None:
            from . import setup_server
            setup_server.stop(self.setup_server)
        self.set_phase("stopped")
