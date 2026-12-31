# Copyright Efficiency Solutions LLC. Licensed under the PolyForm Shield License 1.0.0 (see LICENSE.md).
"""First start: check the PC, get the model files (found on the PC or downloaded), check every file's SHA-256,
prepare the files the engine reads, pick the settings for this PC. Each step is skipped when its result is there.

Progress goes to a dict the setup page polls ({"step", "steps", "detail", "pct", "error", "done"}).
How a model is prepared is its family's (families/<family>.py in the server folder), with the engine's own tools.
"""
import json
import os
import subprocess
import sys
import threading
import time
from pathlib import Path
from types import SimpleNamespace

from . import components, download, hardware, models, paths, settings, switch, system, updates

STEPS = ["Checking this computer", "Model files", "Checking the files", "Preparing the model", "Ready"]


class Setup:
    def __init__(self):
        self.state = {"step": 0, "steps": STEPS, "detail": "", "pct": 0.0, "error": "", "done": False,
                      "needs": None, "hardware": None, "model": None, "models": []}
        self.lock = threading.Lock()
        self.thread = None
        self._stop = False
        self._left = None                        # the thread whose work the person skipped

    # ------------------------------------------------------------------ state
    def set(self, **kw):
        with self.lock:
            self.state.update(kw)

    def snapshot(self) -> dict:
        with self.lock:
            return json.loads(json.dumps(self.state))

    def start(self, source: str = "", folder: str = "", model: str = ""):
        """source: 'download' (folder: where to) or 'folder' (the person's files), and the model; saved before the
        work. Without them: go on with what is saved."""
        if self.thread and self.thread.is_alive():
            return
        if source:
            switch.choose(source, folder, model)
        self.set(error="", needs=None)
        self.thread = threading.Thread(target=self._run, daemon=True, name="sumorun-setup")
        self.thread.start()

    def _stopped(self) -> bool:
        return self._stop or threading.current_thread() is self._left

    def _go_on(self) -> None:
        if self._stopped():
            raise InterruptedError("setup stopped")

    def skip(self) -> bool:
        """No model now: SumoServe starts without one, and its settings bring one later. A download that runs ends, and what
        it has stays for the next try; only the model's preparation is not left. After a model switch that failed: back to
        the model before, while its files are here."""
        if self.thread and self.thread.is_alive():
            with self.lock:
                if self.state["step"] > 2:
                    return False
                self._left = self.thread
            self.thread.join(3)                  # a download that hangs ends later, and writes nothing more
            self.thread = None
        info = settings.setup_info()
        before = models.CATALOG.get(info.get("switched_from") or "")
        if before and switch.complete(before, switch.on_disk(before, info)):
            switch.use(before["id"])
            self.start()
            return True
        settings.save_setup(later=True, done=False, model_source=None, prepared={}, files={}, switched_from=None)
        self.set(error="", needs=None, done=True, detail="Starting SumoServe")
        return True

    # ------------------------------------------------------------------ the work
    def _run(self):
        try:
            self._work()
        except Exception as e:  # noqa: BLE001 - shown on the page, never a crash of the app
            if threading.current_thread() is not self._left:
                self.set(error=str(e) or type(e).__name__)

    def _work(self):
        info = settings.setup_info()
        models.refresh()                         # the server may have read a newer list since this process started
        wanted = info.get("model") or models.first()
        model = models.CATALOG.get(wanted)
        self.set(step=0, detail="Memory and disk" if sys.platform == "darwin" else "Graphics card, memory and disk", pct=0, model=_row(model) if model else None)
        hw = hardware.survey(switch.own_folders(info)[0])
        settings.save_setup(hardware=hw)
        self.set(hardware=hardware.one_kind(hw)[0], models=[_row(m) for i, m in models.CATALOG.items() if models.offered(i, wanted, hw)])
        bad = hardware.problems(hw)
        if bad:
            raise RuntimeError(hw.get("driver_help") or hardware.refusal(bad))
        if model is None:
            raise RuntimeError(f"This SumoServe does not run {wanted}. A SumoServe update brings it.")
        prep_dir = switch.prep_dir(model["id"], info)

        # 1. the model files: where the person said they are, or downloaded
        source = info.get("model_source")
        files = {r: p for r, p in (info.get("files") or {}).items() if Path(p).is_file()}
        if len(files) < len(model["files"]):
            if source == "folder":
                self.set(step=1, detail=f"Searching {info.get('model_folder')}")
                model, files = self._find(model, Path(info.get("model_folder") or ""))
                info = settings.save_setup(model=model["id"], model_entry=models.feed_entry(model["id"]))
                prep_dir = switch.prep_dir(model["id"], info)
                self.set(model=_row(model))
            elif source == "download":
                files = {**switch.on_disk(model, info), **files}
            else:
                self.set(step=1, needs="model", detail="Select a model")
                return
        short = switch.space_problem(model, info, files)
        if short:
            raise RuntimeError(short)
        self._engine(model, hw)
        if len(files) < len(model["files"]):
            files = self._download(model, switch.own_folders(info)[0], files)
        self._go_on()
        settings.save_setup(files=files)

        # 2. every file checked against its SHA-256 (cached by path, size and time)
        self.set(step=2, pct=0)
        cache_p = paths.RUN_DIR / "verified.json"
        try:
            cache = json.loads(cache_p.read_text())
        except (OSError, ValueError):
            cache = {}
        total = sum(f["bytes"] for f in model["files"])
        base = 0
        for f in model["files"]:
            p = Path(files[f["role"]])
            st = p.stat()
            key = f"{p}|{st.st_size}|{int(st.st_mtime)}"
            if cache.get(key) != f["sha256"]:
                self.set(detail=f"{p.name} ({f['bytes'] / 1e9:.1f} GB)")

                def read(done, size, b=base):
                    self._go_on()
                    self.set(pct=100 * (b + done) / total)
                got = download.sha256(p, read)
                if got != f["sha256"]:
                    raise RuntimeError(f"{p.name} is not the file SumoServe expects (its SHA-256 differs): it may be "
                                       f"damaged or another version. Download it again, or choose another folder.")
                cache[key] = got
                paths.RUN_DIR.mkdir(parents=True, exist_ok=True)
                cache_p.write_text(json.dumps(cache, indent=1))
            base += f["bytes"]
            self.set(pct=100 * base / total)

        # 3. the prepared files
        with self.lock:                          # from here on Skip is refused
            self._go_on()
            self.state.update(step=3, pct=0)
        prepared = self._prepare(model, files, prep_dir)
        picked = hardware.pick(hw)
        settings.save_setup(prepared=prepared, prep_dir=str(prep_dir), prep_base=str(switch.prep_bases(info)[0]), picked=picked,
                            model=model["id"], later=False, switched_from=None, done=True, done_at=time.strftime("%Y-%m-%d %H:%M:%S"))
        self.set(step=4, pct=100, detail="Starting SumoServe", done=True)

    def _find(self, model: dict, folder: Path) -> tuple:
        """The chosen model's files in the folder, or those of the first other model that is complete there."""
        if not folder.is_dir():
            raise RuntimeError(f"The folder {folder} does not exist.")
        by_size = switch.scan(folder)
        rows = [model, *(models.CATALOG[r["id"]] for r in self.snapshot()["models"] if r["id"] != model["id"]),
                *(m for m in models.CATALOG.values() if m.get("newer") and m["id"] != model["id"])]
        for m in rows:
            got = switch.match(m, by_size)
            if switch.complete(m, got):
                return m, got
        def there(m):
            part = switch.match(m, by_size, renamed=False)
            return sum(f["bytes"] for f in m["files"] if f["role"] in part)
        most = max(rows, key=there)
        if there(most):
            part = switch.match(most, by_size, renamed=False)
            gone = max((f for f in most["files"] if f["role"] not in part), key=lambda f: f["bytes"])
            raise RuntimeError(f"{most['title']} {most['build_title']} is not complete in {folder}: {gone['name']} "
                               f"({gone['bytes'] / 1e9:.1f} GB) is missing.")
        raise RuntimeError(f"No model that SumoServe runs is in {folder}.")

    def _download(self, model: dict, into: Path, have: dict | None = None) -> dict:
        out = {}
        total = sum(f["bytes"] for f in model["files"])
        base = 0
        for f in model["files"]:
            # a file already on the PC (another model shares it, or it was downloaded before) is not fetched again
            known = [Path(p) for p in ((have or {}).get(f["role"]), into / f["name"]) if p]
            ready = next((p for p in known if p.is_file() and p.stat().st_size == f["bytes"]), None)
            if ready is not None:
                out[f["role"]] = str(ready)
                base += f["bytes"]
                continue
            self.set(step=1, detail=f"Downloading {f['name']}")

            def prog(done, size, bps, b=base):
                speed = f" at {bps / 1e6:.0f} MB/s" if bps else ""
                self.set(pct=100 * (b + done) / total,
                         detail=f"Downloading {f['name']}: {done / 1e9:.1f} of {size / 1e9:.1f} GB{speed}")

            def checking(done, size, b=base):
                self._go_on()
                self.set(pct=100 * (b + size) / total, detail=f"Checking {f['name']}: {100 * done / size:.0f}%")
            out[f["role"]] = str(download.fetch(models.url(model, f), into / f["name"], f["bytes"], f["sha256"],
                                                progress=prog, stop=self._stopped, checking=checking))
            self._go_on()
            switch.note_fetched(out[f["role"]])
            base += f["bytes"]
        return out

    def _run_tool(self, args: list, what: str):
        py = paths.server_python()
        log = paths.LOGS / "setup.log"
        paths.LOGS.mkdir(parents=True, exist_ok=True)
        with open(log, "a", encoding="utf-8") as lf:
            lf.write(f"\n{time.strftime('%H:%M:%S')} {what}: {' '.join(str(a) for a in args)}\n")
            lf.flush()
            r = subprocess.run([str(py), "-E", "-s", *[str(a) for a in args]], cwd=paths.SERVER_DIR,
                               stdout=lf, stderr=subprocess.STDOUT, stdin=subprocess.DEVNULL, **system.CHILD)
        if r.returncode != 0:
            raise RuntimeError(f"{what} failed (exit {r.returncode}); details in {log}")

    def _prepare(self, model: dict, files: dict, prep: Path) -> dict:
        run = SimpleNamespace(step=lambda words, pct: self.set(detail=words, pct=pct), tool=self._run_tool, server=paths.SERVER_DIR,
                              log=paths.LOGS / "setup.log", hw=hardware.one_kind(settings.setup_info().get("hardware") or {})[0])
        made = models.FAMILIES[model["family"]].prepare(run, model["quant"], files, prep)
        self.set(pct=100, detail="Prepared")
        return {**made, "quant": model["quant"], "family": model["family"]}

    def _engine(self, model: dict, hw: dict):
        """The model's engine program, when this PC lacks it or the components feed has a newer one."""
        kind = hardware.engine_for(hw)
        cid = components.engine_id(model["family"], kind)
        have = components.engine(model["family"], model["engine"], kind).is_file()
        if have and not (updates.enabled() and components.newer(cid)):
            return

        def prog(done, size, bps):
            self.set(pct=100 * done / size, detail=f"Downloading the engine: {done / 1e6:.0f} of {size / 1e6:.0f} MB")
        self.set(step=1, pct=0, detail="Downloading the engine")
        try:
            got = components.get([cid], progress=prog, stop=self._stopped)
        except (OSError, ValueError):
            if not have:
                raise
            return                               # the one here goes on; the next check tries again
        if not got and not have:
            raise RuntimeError(f"The engine for {model['title']} is not on this computer. A SumoServe update brings it.")


def _row(m: dict) -> dict:
    """A model as the setup page shows it."""
    return {"id": m["id"], "title": m["title"], "quant": m["build_title"] + (" · Beta" if m.get("beta") else ""), "summary": m["summary"],
            "download_gb": models.download_gb(m), "prepared_gb": m["prepared_gb"], "memory_gb": m.get("memory_gb")}


def ready() -> bool:
    info = settings.setup_info()
    prep = info.get("prepared") or {}
    family = models.FAMILIES.get(prep.get("family", "qwen4"))       # an older record has no "family": Qwen4
    return bool(info.get("done") and family and family.ready(prep, info.get("files") or {}))


def later() -> bool:
    """The person skipped the model: SumoServe runs without one."""
    return bool(settings.setup_info().get("later")) and not ready()
