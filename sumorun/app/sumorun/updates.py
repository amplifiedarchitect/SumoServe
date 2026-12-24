# Copyright Efficiency Solutions LLC. Licensed under the PolyForm Shield License 1.0.0 (see LICENSE.md).
"""SumoServe's updates, shown as one strip in the page's top bar; never a dialog or a window.

The server checks the signed feeds (feeds.py) when it starts and about every hour. A newer SumoServe downloads in the
background when the person asks. "Restart to update" waits until no answer is being written, then the server ends with
UPDATE_CODE; the app (host.py) starts the setup silently, and the setup starts SumoServe again. A new model is a notice
that shows once. A newer component (components.py) comes and goes into use by itself. "Check for updates" off: nothing is
asked, downloaded or swapped by itself; "Check now" (check_now) looks once, and what it finds waits for a click.
SUMORUN_OFFLINE=1: no request at all. The Microsoft Store updates its own build: there only the model list is read.
"""
import ctypes
import datetime
import json
import os
import random
import shutil
import subprocess
import threading
import time
import urllib.error
from pathlib import Path

from . import __version__, components, download, feeds, fetcher, hardware, models, paths, settings, signing, switch

UPDATE_CODE = 76                   # the server's exit code that asks the app to install the update
EVERY, FIRST = 3600.0, 5.0         # seconds between checks (10% jitter), and before the first one
PROVEN = 30                        # seconds a new server folder runs before it counts as good
NEW_FOR_DAYS = 21                  # an upgraded install also hears of models published this recently
RECORD = paths.RUN_DIR / "update.json"
FOLDER = paths.DATA_DIR / "update"
JOB = fetcher.Job("sumorun-update")
PARTS = fetcher.Job("sumorun-parts")   # components a person asked for
_lock = threading.RLock()
_checking = threading.Lock()       # one reader of the feeds at a time
_getting = threading.Lock()        # one writer of the components at a time
_wake = threading.Event()
_waiting = threading.Event()       # "Restart to update" was clicked and an answer is still being written
_started = False


def _log(*a):
    print("[sumo-run] updates:", *a, flush=True)


# ---------------------------------------------------------------- the record
# want: downloading; ready: downloaded; install: handed to the setup; updated, failed: how that ended; closed: the
# version whose notice was closed; seen: models told about; since: models published after this day are news.
# With "Check for updates" off: asked: Check now was pressed; parts: the components may go into use; parts_closed
def record() -> dict:
    try:
        d = json.loads(RECORD.read_text(encoding="utf-8"))
        return d if isinstance(d, dict) else {}
    except (OSError, ValueError):
        return {}


def _save(**kw) -> dict:
    with _lock:
        d = {k: v for k, v in {**record(), **kw}.items() if v is not None}
        feeds.write(RECORD, json.dumps(d, indent=1).encode())
        return d


# ---------------------------------------------------------------- when to check
def store_build() -> bool:
    """Installed by the Microsoft Store (the process has a package identity)."""
    if os.name != "nt":
        return False
    n = ctypes.c_uint32(0)
    return ctypes.windll.kernel32.GetCurrentPackageFullName(ctypes.byref(n), None) != 15700     # APPMODEL_ERROR_NO_PACKAGE


def offline() -> bool:
    return os.environ.get("SUMORUN_OFFLINE") == "1"


def enabled() -> bool:
    """SumoServe checks by itself."""
    return bool(settings.load()["values"]["check_updates"]) and not offline()


def shown() -> bool:
    """What the feeds say is shown: the checks are on, or a person pressed Check now."""
    return enabled() or bool(record().get("asked")) and not offline()


def swaps() -> bool:
    """Downloaded components go into use: the checks are on, or a person clicked their Download."""
    return enabled() or bool(record().get("parts")) and not offline()


def check() -> list:
    """Read each feed once. A feed that cannot be read or is not right changes nothing; the errors, in order."""
    errors = []
    with _checking:
        for name in ("app", "models", "components"):
            if name != "models" and store_build():
                continue
            try:
                if feeds.refresh(name) is not None:
                    _log(f"{feeds.NAMES[name]} is new")
                    if name == "models":
                        models.refresh()
            except (OSError, feeds.FeedError) as e:
                _log(f"{feeds.NAMES[name]} not used: {e}")
                errors.append(e)
                if isinstance(e, OSError) and not isinstance(e, urllib.error.HTTPError):
                    break                          # the server cannot be reached: the next feed cannot either
    return errors


def check_now() -> str:
    """The Check now button, whatever the setting says: one look. The answer in words, "" when the strip has it."""
    if store_build():
        return "The Microsoft Store updates this copy of SumoServe."
    if offline():
        return "SumoServe is in offline mode (SUMORUN_OFFLINE=1): it makes no requests."
    errors = check()
    _save(asked=True, closed=None, parts_closed=None)
    now = view()
    if now["app"] or now["parts"] or now["model"]:
        return ""
    if errors:
        e = errors[0]
        if isinstance(e, feeds.FeedError):
            return f"The update list was not accepted: {e}."
        if isinstance(e, urllib.error.HTTPError):
            return f"amplifiedarchitect.com answered with error {e.code}. Try again later."
        return "amplifiedarchitect.com could not be reached. Check your internet connection and try again."
    if enabled() and any(map(components.newer, _component_ids())):
        _wake.set()
        return "A small update is downloading. SumoServe uses it when no model is loaded."
    return "SumoServe is up to date."


def _component_ids() -> list:
    """The server folder and the engine of the model in use."""
    info = settings.setup_info()
    now = switch.current(info)
    if store_build() or now is None:
        return [] if store_build() else ["server"]
    model = models.CATALOG.get(now)
    if not model:
        return []
    return ["server", components.engine_id(model["family"], hardware.engine_for(info.get("hardware") or hardware.survey()))]


def get_components() -> None:
    """The newer server folder and the newer engine of the model in use, in the background: no click, no notice."""
    if PARTS.running():
        return
    with _getting:
        for e in components.get(_component_ids()):
            _log(f"{e['id']} {e['version']} is downloaded")


def _swap(idle, end) -> None:
    """Start the server again with the components that wait, once nothing runs and no model is loaded."""
    quiet = 0
    while quiet < 3:
        time.sleep(1 if paths.TEST else 5)
        quiet = quiet + 1 if swaps() and not (_waiting.is_set() or JOB.running() or PARTS.running()) and idle() else 0
    _log("the server starts again with the new components")
    end(components.SWAP_CODE)


def start(idle, end) -> None:
    """The server is up: check now and then about every hour. idle(): no answer, no loaded model; end(code) stops the server."""
    global _started
    with _lock:
        if _started:
            return
        _started = True
    every = float(os.environ.get("SUMORUN_FEED_SECONDS") or EVERY) if paths.TEST else EVERY

    proven = threading.Timer(PROVEN, components.passed, (True,))      # this server folder works
    proven.daemon = True                                              # a restart before that never waits for it
    proven.start()

    def loop():
        swapping = False
        feed = newest()
        if feed and record().get("want") == feed["version"]:
            try:
                start_download()
            except (ValueError, OSError) as e:
                _log("download not resumed:", e)
        _wake.wait(min(FIRST, every))
        while True:
            _wake.clear()
            try:
                if enabled():
                    check()
                    get_components()
                if components.waiting() and swaps() and not swapping:
                    swapping = True
                    threading.Thread(target=_swap, args=(idle, end), daemon=True, name="sumorun-swap").start()
            except Exception as e:             # noqa: BLE001 - a failed check never ends the checks
                _log("check failed:", repr(e))
            _wake.wait(every * random.uniform(0.9, 1.1))
    threading.Thread(target=loop, daemon=True, name="sumorun-updates").start()


def poke() -> None:
    """The setting was changed: check now when it was turned on. An update that was clicked stays; other finds do not."""
    rec = record()
    _save(asked=True if rec.get("want") or rec.get("ready") else None, parts=None, parts_closed=None)
    _wake.set()


# ---------------------------------------------------------------- a newer SumoServe
def newest() -> dict | None:
    """The app feed, when it names a version newer than this one."""
    if not shown() or store_build():
        return None
    feed = feeds.kept("app")
    return feed if feed and feeds.version(feed["version"]) > feeds.version(__version__) else None


def _engine_here(kind: str) -> str:
    """The engine archive this install was made from (written by the setup)."""
    folder = paths.ENGINE12_DIR if kind == "cuda12" else paths.ENGINE_DIR
    try:
        return (folder / "archive.txt").read_text(encoding="utf-8").strip() if (folder / "sumoserve-engine.exe").is_file() else ""
    except OSError:
        return ""


def _files(feed: dict) -> list:
    """What this PC downloads: the setup, and its engine archive only when it is not the installed one."""
    kind = hardware.engine_for(settings.setup_info().get("hardware") or hardware.survey())
    engines = [e for e in feed["engines"] if e["kind"] == kind and e["name"] != _engine_here(kind)]
    return [feed["setup"], *engines]


def _folder(feed: dict) -> Path:
    return FOLDER / feed["version"]


def _ready(feed: dict) -> bool:
    return record().get("ready") == feed["version"] and (_folder(feed) / feed["setup"]["name"]).is_file()


def start_download() -> dict:
    feed = newest()
    if feed is None:
        raise ValueError("SumoServe is up to date.")
    into = _folder(feed)
    if FOLDER.is_dir():
        for old in FOLDER.iterdir():             # what an earlier version left
            if old != into:
                shutil.rmtree(old, ignore_errors=True)

    def done():
        setup = into / feed["setup"]["name"]
        if not signing.verify(setup.read_bytes(), feed["setup"]["signature"]):
            setup.unlink()
            raise OSError("the update's signature is not SumoServe's: deleted")
        _save(ready=feed["version"], failed=None, want=None)
    _save(closed=None, failed=None, want=feed["version"])          # a server restart meanwhile: start() goes on with it
    files = [f for f in _files(feed) if not ((into / f["name"]).is_file() and
                                             download.sha256(into / f["name"]) == f["sha256"])]
    return JOB.start(feed["version"], f"SumoServe {feed['version']}", files, into, on_done=done)


def restart(busy, end) -> None:
    """Install the downloaded update as soon as busy() is False: end(UPDATE_CODE) hands over to the app."""
    feed = newest()
    if feed is None or not _ready(feed):
        raise ValueError("The update is not downloaded yet.")
    if fetcher.running():
        raise ValueError(f"{fetcher.state().get('title')} is downloading. Cancel it or wait for it to finish.")
    if _waiting.is_set():
        return
    _waiting.set()

    def wait():
        idle = 0
        while idle < 2:                          # two quiet looks in a row: not the gap between two requests
            if not _waiting.is_set():
                return
            idle = 0 if busy() else idle + 1
            time.sleep(0.25)
        _save(install=feed["version"], failed=None)
        _log(f"the server stops; the app installs SumoServe {feed['version']}")
        end(UPDATE_CODE)
    threading.Thread(target=wait, daemon=True, name="sumorun-update-wait").start()


def cancel() -> None:
    _waiting.clear()
    _save(want=None)
    JOB.cancel()


# ---------------------------------------------------------------- newer components with the checks off: only on a click
def start_parts() -> dict:
    now = _parts_view()
    if now is None:
        raise ValueError("SumoServe is up to date.")
    ids = _component_ids()

    def done():
        with _getting:
            components.get(ids)
        _save(parts=True)
        _wake.set()                              # the loop swaps them in once no model is loaded
    _save(parts_closed=None)
    files = [{"url": e["url"], "name": components.pack(e).name, "bytes": e["bytes"], "sha256": e["sha256"]}
             for e in map(components.newer, ids) if e]
    return PARTS.start("parts", "The update", files, components.FOLDER, on_done=done)


def _parts_view() -> dict | None:
    if enabled() or not shown() or store_build():
        return None
    job, rec = PARTS.state(), record()
    if job.get("state") == "downloading":
        return {"state": "downloading", **{k: job.get(k) for k in ("done", "total", "checking")}}
    new = [e["id"] for e in map(components.newer, _component_ids()) if e]
    ids = new or [cid for cid, r in components.state().items() if r.get("next")] if new or components.waiting() else []
    if not ids or rec.get("parts_closed"):
        return None
    out = {"engine": "server" not in ids}
    if job.get("state") == "failed":
        return {**out, "state": "failed", "error": job.get("error")}
    return {**out, "state": "available" if new or not rec.get("parts") else "ready"}


# ---------------------------------------------------------------- the app's side (host.py, no server running)
def install() -> subprocess.Popen:
    """Start the downloaded setup, silent, over this install. It stops SumoServe, replaces it and starts it again."""
    feed = feeds.kept("app")
    if not feed or feed["version"] != record().get("install"):
        raise ValueError("the downloaded update is not the newest one any more")
    setup = _folder(feed) / feed["setup"]["name"]
    if download.sha256(setup) != feed["setup"]["sha256"]:
        raise ValueError(f"{setup.name} changed after its download")
    return subprocess.Popen(
        [str(setup), "/VERYSILENT", "/SUPPRESSMSGBOXES", "/NORESTART", "/UPDATE=1", f"/DIR={paths.APP_DIR}",
         f"/LOG={paths.LOGS / 'update.log'}"], cwd=setup.parent, stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL, creationflags=0x00000208 if os.name == "nt" else 0)      # detached, its own group


def install_failed(why: str) -> None:
    _save(install=None, failed={"version": record().get("install"), "error": why})


def after_start() -> None:
    """SumoServe starts: did the setup it handed over to finish?"""
    rec = record()
    if "since" not in rec:
        upgraded = bool(settings.setup_info().get("done"))
        day = datetime.date.today() - datetime.timedelta(days=NEW_FOR_DAYS if upgraded else 0)
        rec = _save(since=day.isoformat())
    want = rec.get("install")
    if not want:
        return
    if feeds.version(__version__) >= feeds.version(want):
        feed = feeds.kept("app") or {}
        _save(install=None, ready=None, failed=None, updated={"version": __version__, "notes": feed.get("notes")
                                                              if feed.get("version") == __version__ else None})
        shutil.rmtree(FOLDER, ignore_errors=True)
    else:
        install_failed("The setup did not finish.")


# ---------------------------------------------------------------- the page's strip
def _app_view() -> dict | None:
    rec = record()
    if rec.get("updated"):
        return {"state": "updated", **rec["updated"]}
    feed = newest()
    if feed is None:
        return None
    out = {"version": feed["version"], "notes": feed["notes"]}
    job = JOB.state() if JOB.state().get("id") == feed["version"] else {}
    failed = rec.get("failed") or {}
    if job.get("state") == "downloading":
        return {**out, "state": "downloading", **{k: job.get(k) for k in ("done", "total", "checking")}}
    if _waiting.is_set():
        return {**out, "state": "waiting"}
    if rec.get("closed") == feed["version"]:
        return None
    if job.get("state") == "failed":
        return {**out, "state": "failed", "error": job.get("error")}
    if _ready(feed):
        return {**out, "state": "ready", "error": failed.get("error") if failed.get("version") == feed["version"] else None}
    return {**out, "state": "available"}


def _model_view() -> dict | None:
    rec = record()
    hw = settings.setup_info().get("hardware")
    fresh = [m for m in models.published() if m["published"] > rec.get("since", "9999") and m["id"] not in rec.get("seen", [])
             and models.offered(m["id"], hw=hw)]
    if not fresh:
        return None
    m = max(fresh, key=lambda x: x["published"])
    alone = sum(x["title"] == m["title"] for x in models.CATALOG.values()) == 1
    return {"id": m["id"], "title": m["title"] if alone else f"{m['title']} {m['build_title']}",
            "page": models.hf_page(models.CATALOG[m["id"]])}


def view() -> dict:
    return {"app": _app_view(), "parts": _parts_view(), "model": _model_view() if shown() else None, "by_hand": not store_build()}


def tray_ready() -> str:
    """The version a restart installs, or "" (the tray's dot and its item)."""
    feed = newest()
    return feed["version"] if feed and _ready(feed) else ""


def close(what: str, which: str) -> None:
    """A notice was shown (a model, the update done) or closed (an update): it does not come back."""
    if what == "model":
        with _lock:
            _save(seen=sorted({*record().get("seen", []), which})[-500:])
    elif what == "parts":
        _save(parts_closed=True)
    elif record().get("updated"):
        _save(updated=None)
    else:
        _save(closed=which)
