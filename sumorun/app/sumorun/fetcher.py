# Copyright Efficiency Solutions LLC. Licensed under the PolyForm Shield License 1.0.0 (see LICENSE.md).
"""Download a model in the background while the server keeps running (the old Download stopped the
server and had no Cancel). Only the files not already on the PC come down (switch._on_disk), into the download folder,
each checked against its SHA-256 (download.fetch). When it is done the model is on this PC: the picker lists it, and
Use this model prepares it the first time, like every other model. One download at a time.

Cancel stops it and deletes the half-downloaded file. A server that stops mid-download keeps the .part file: the next
Download goes on from where it stopped."""
import json
import shutil
import threading
import time
from pathlib import Path

from . import download, models, paths, settings

_lock = threading.Lock()
_job = {}          # id, title, file, done, total, bps, checking (% of the file read back), state (downloading | done | failed | cancelled), error
_stop = threading.Event()


def state() -> dict:
    with _lock:
        return dict(_job)


def running() -> bool:
    return state().get("state") == "downloading"


def _set(**kw):
    with _lock:
        _job.update(kw)


def missing(model: dict, info: dict) -> list:
    from . import switch
    have = switch._on_disk(model, info)
    return [f for f in model["files"] if f["role"] not in have]


def start(model_id: str) -> dict:
    if not models.offered(model_id, hw=settings.setup_info().get("hardware")):
        raise ValueError(f"SumoServe has no model {model_id!r}")
    if running():
        raise ValueError(f"{state().get('title')} is downloading. Cancel it or wait for it to finish.")
    info = settings.setup_info()
    model = models.CATALOG[model_id]
    todo = missing(model, info)
    if not todo:
        raise ValueError(f"{model['title']} {model['build_title']} is already on this PC.")
    into = Path(info.get("model_dir") or paths.DATA_DIR / "models")
    into.mkdir(parents=True, exist_ok=True)
    need = sum(f["bytes"] for f in todo)
    part = sum((into / (f["name"] + ".part")).stat().st_size for f in todo if (into / (f["name"] + ".part")).is_file())
    free = shutil.disk_usage(into).free
    if free < need - part + (2 << 30):
        raise ValueError(f"Not enough disk space: it needs {(need - part) / 1e9:.1f} GB, "
                         f"{free / 1e9:.1f} GB is free on {into.anchor or into}.")
    _stop.clear()
    _set(id=model_id, title=f"{model['title']} {model['build_title']}", file="", done=part, total=need, bps=0,
         state="downloading", error="", into=str(into), checking=None)
    threading.Thread(target=_run, args=(model, todo, into), daemon=True, name="sumorun-download").start()
    return state()


def cancel() -> dict:
    if running():
        _stop.set()
    return state()


def _run(model: dict, todo: list, into: Path):
    base = 0
    current = None
    try:
        for f in todo:
            current = into / f["name"]
            _set(file=f["name"], checking=None)

            def prog(done, size, bps, b=base):
                _set(done=b + done, bps=bps)

            def checking(done, size, b=base):
                _set(done=b + size, bps=0, checking=round(100 * done / size))
            p = download.fetch(models.url(model, f), current, f["bytes"], f["sha256"], progress=prog,
                               stop=_stop.is_set, checking=checking)
            _remember_checked(p, f["sha256"])
            base += f["bytes"]
        _set(state="done", done=base, bps=0, file="")
    except InterruptedError:
        if current is not None:
            current.with_name(current.name + ".part").unlink(missing_ok=True)
        _set(state="cancelled", bps=0)
    except Exception as e:                       # noqa: BLE001 - the page shows why it failed
        _set(state="failed", error=str(e), bps=0)


def _remember_checked(p: Path, digest: str):
    """The file was checked as it came down: the setup step that checks every file skips it (setup_flow's cache)."""
    cache_p = paths.RUN_DIR / "verified.json"
    try:
        cache = json.loads(cache_p.read_text())
    except (OSError, ValueError):
        cache = {}
    st = p.stat()
    cache[f"{p}|{st.st_size}|{int(st.st_mtime)}"] = digest
    paths.RUN_DIR.mkdir(parents=True, exist_ok=True)
    tmp = cache_p.with_name(cache_p.name + f".{int(time.time() * 1000)}.tmp")
    tmp.write_text(json.dumps(cache, indent=1))
    tmp.replace(cache_p)
