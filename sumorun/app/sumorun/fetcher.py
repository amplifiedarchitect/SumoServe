# Copyright Efficiency Solutions LLC. Licensed under the PolyForm Shield License 1.0.0 (see LICENSE.md).
"""Downloads in the background while the server keeps running (Job): the models, one at a time (start, cancel, state),
and SumoServe's own updates (updates.py). Only the files not already on the PC come down (switch.on_disk), into the
download folder, each checked against its SHA-256 (download.fetch). When it is done the model is on this PC: the picker
lists it, and Use this model prepares it the first time, like every other model.

Cancel stops it and deletes the half-downloaded file. A server that stops mid-download keeps the .part file: the next
Download goes on from where it stopped."""
import json
import shutil
import threading
import time
from pathlib import Path

from . import download, models, paths, settings, switch


class Job:
    def __init__(self, thread_name: str):
        self._lock = threading.Lock()
        # id, title, file, done, total, bps, checking (% of the file read back), error,
        # state (downloading | done | failed | cancelled)
        self._job = {}
        self._stop = threading.Event()
        self._name = thread_name

    def state(self) -> dict:
        with self._lock:
            return dict(self._job)

    def running(self) -> bool:
        return self.state().get("state") == "downloading"

    def _set(self, **kw):
        with self._lock:
            self._job.update(kw)

    def start(self, job_id: str, title: str, files: list, into: Path, on_file=None, on_done=None) -> dict:
        """files: [{"url", "name", "bytes", "sha256"}]; on_file(path, file) after each one is checked, on_done() after
        the last one, before "done"."""
        into.mkdir(parents=True, exist_ok=True)
        need = sum(f["bytes"] for f in files)
        parts = [into / (f["name"] + ".part") for f in files]
        part = sum(p.stat().st_size for p in parts if p.is_file())
        free = shutil.disk_usage(into).free
        if free < need - part + (2 << 30):
            raise ValueError(f"Not enough disk space: it needs {(need - part) / 1e9:.1f} GB, "
                             f"{free / 1e9:.1f} GB is free on {into.anchor or into}.")
        with self._lock:
            if self._job.get("state") == "downloading":
                raise ValueError(f"{self._job.get('title')} is downloading. Cancel it or wait for it to finish.")
            self._stop.clear()
            self._job = {"id": job_id, "title": title, "file": "", "done": part, "total": need, "bps": 0,
                         "state": "downloading", "error": "", "into": str(into), "checking": None}
        threading.Thread(target=self._run, args=(files, into, on_file, on_done), daemon=True, name=self._name).start()
        return self.state()

    def cancel(self) -> dict:
        if self.running():
            self._stop.set()
        return self.state()

    def _run(self, files: list, into: Path, on_file=None, on_done=None):
        base, current = 0, None
        try:
            for f in files:
                current = into / f["name"]
                self._set(file=f["name"], checking=None)

                def prog(done, size, bps, b=base):
                    self._set(done=b + done, bps=bps)

                def checking(done, size, b=base):
                    self._set(done=b + size, bps=0, checking=round(100 * done / size))
                p = download.fetch(f["url"], current, f["bytes"], f["sha256"], progress=prog, stop=self._stop.is_set,
                                   checking=checking)
                if on_file:
                    on_file(p, f)
                base += f["bytes"]
            if on_done:
                on_done()
            self._set(state="done", done=base, bps=0, file="")
        except InterruptedError:
            if current is not None:
                current.with_name(current.name + ".part").unlink(missing_ok=True)
            self._set(state="cancelled", bps=0)
        except Exception as e:                       # noqa: BLE001 - the page shows why it failed
            self._set(state="failed", error=str(e), bps=0)


MODEL = Job("sumorun-download")
state, running, cancel = MODEL.state, MODEL.running, MODEL.cancel


def missing(model: dict, info: dict) -> list:
    have = switch.on_disk(model, info)
    return [f for f in model["files"] if f["role"] not in have]


def start(model_id: str, on_done=None) -> dict:
    if not models.offered(model_id, hw=settings.setup_info().get("hardware")):
        raise ValueError(f"SumoServe has no model {model_id!r}")
    if running():
        raise ValueError(f"{state().get('title')} is downloading. Cancel it or wait for it to finish.")
    info = settings.setup_info()
    model = models.CATALOG[model_id]
    todo = missing(model, info)
    if not todo:
        raise ValueError(f"{model['title']} {model['build_title']} is already on this computer.")
    short = switch.space_problem(model, info, switch.on_disk(model, info))
    if short:
        raise ValueError(short)
    return MODEL.start(model_id, f"{model['title']} {model['build_title']}",
                       [{"url": models.url(model, f), "name": f["name"], "bytes": f["bytes"], "sha256": f["sha256"]}
                        for f in todo],
                       switch.own_folders(info)[0],
                       on_file=lambda p, f: _remember_checked(p, f["sha256"]), on_done=on_done)


def _remember_checked(p: Path, digest: str):
    """The file was checked as it came down: the setup step that checks every file skips it (setup_flow's cache)."""
    switch.note_fetched(p)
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
