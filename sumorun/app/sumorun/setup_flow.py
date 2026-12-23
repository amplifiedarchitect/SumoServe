# Copyright Efficiency Solutions LLC. Licensed under the PolyForm Shield License 1.0.0 (see LICENSE.md).
"""First start: check the PC, get the model files (found on the PC or downloaded), check every file's SHA-256,
prepare the files the engine reads, pick the settings for this PC. Each step is skipped when its result is there.

Progress goes to a dict the setup page polls ({"step", "steps", "detail", "pct", "error", "done"}).
How a model is prepared is its family's (families/<family>.py in the server folder), with the engine's own tools.
"""
import json
import os
import subprocess
import threading
import time
from pathlib import Path
from types import SimpleNamespace

from . import components, download, hardware, models, paths, settings, updates

STEPS = ["Checking this PC", "Model files", "Checking the files", "Preparing the model", "Ready"]
NO_WINDOW = 0x08000000 if os.name == "nt" else 0


class Setup:
    def __init__(self):
        self.state = {"step": 0, "steps": STEPS, "detail": "", "pct": 0.0, "error": "", "done": False,
                      "needs": None, "hardware": None, "model": None}
        self.lock = threading.Lock()
        self.thread = None
        self._stop = False

    # ------------------------------------------------------------------ state
    def set(self, **kw):
        with self.lock:
            self.state.update(kw)

    def snapshot(self) -> dict:
        with self.lock:
            return json.loads(json.dumps(self.state))

    def start(self, **choice):
        """choice: source='folder' + folder=PATH, or source='download' (+ model_dir); saved before the work."""
        if self.thread and self.thread.is_alive():
            return
        if choice:
            save = {"model_source": choice.get("source")}
            if choice.get("folder"):
                save["model_folder"] = str(choice["folder"])
            if choice.get("model_dir"):
                save["model_dir"] = str(choice["model_dir"])
            settings.save_setup(**save)
        self.set(error="", needs=None)
        self.thread = threading.Thread(target=self._run, daemon=True, name="sumorun-setup")
        self.thread.start()

    # ------------------------------------------------------------------ the work
    def _run(self):
        try:
            self._work()
        except Exception as e:  # noqa: BLE001 - shown on the page, never a crash of the app
            self.set(error=str(e) or type(e).__name__)

    def _work(self):
        info = settings.setup_info()
        models.refresh()                         # the server may have read a newer list since this process started
        model = models.CATALOG.get(info.get("model", models.DEFAULT))
        if model is None:
            raise RuntimeError(f"This SumoServe does not run {info['model']}. A SumoServe update brings it.")
        prep_dir = Path(info.get("prep_dir") or paths.DATA_DIR / "prepared")
        self.set(step=0, detail="Graphics card, memory and disk", pct=0, model={
            "title": model["title"], "quant": model["quant"], "description": model["description"],
            "download_gb": models.download_gb(model), "prepared_gb": model["prepared_gb"]})
        hw = hardware.survey(prep_dir)
        self.set(hardware=hw)
        # the disk need counts only files still to download: the source can say "download" while every file is
        # already on the PC
        have = dict(info.get("files") or {})
        missing = sum(f["bytes"] for f in model["files"]
                      if not (have.get(f["role"]) and Path(have[f["role"]]).is_file()
                              and Path(have[f["role"]]).stat().st_size == f["bytes"]))
        need = (0 if models.is_prepared(model, prep_dir) else model["prepared_gb"]) + \
            (missing / 1e9 if info.get("model_source") == "download" else 0)
        bad = hardware.problems(hw, need_disk_gib=need)
        if bad:
            raise RuntimeError(hardware.refusal(bad))
        settings.save_setup(hardware=hw)
        self._engine(model, hw)

        # 1. the model files: where the person said they are, or downloaded
        source = info.get("model_source")
        files = dict(info.get("files") or {})
        if not all(files.get(f["role"]) and Path(files[f["role"]]).is_file() for f in model["files"]):
            if source == "folder":
                self.set(step=1, detail=f"Searching {info.get('model_folder')}")
                files = self._find(model, Path(info.get("model_folder") or ""))
            elif source == "download":
                files = self._download(model, Path(info.get("model_dir") or paths.DATA_DIR / "models"), files)
            else:
                self.set(step=1, needs="model", detail="Select a model source")
                return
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
                got = download.sha256(p, lambda d, t, b=base: self.set(pct=100 * (b + d) / total))
                if got != f["sha256"]:
                    raise RuntimeError(f"{p.name} is not the file SumoServe expects (its SHA-256 differs): it may be "
                                       f"damaged or another version. Download it again, or choose another folder.")
                cache[key] = got
                paths.RUN_DIR.mkdir(parents=True, exist_ok=True)
                cache_p.write_text(json.dumps(cache, indent=1))
            base += f["bytes"]
            self.set(pct=100 * base / total)

        # 3. the prepared files
        self.set(step=3, pct=0)
        prepared = self._prepare(model, files, prep_dir)
        picked = hardware.pick(hw)
        settings.save_setup(prepared=prepared, prep_dir=str(prep_dir), picked=picked, model=model["id"],
                            done=True, done_at=time.strftime("%Y-%m-%d %H:%M:%S"))
        self.set(step=4, pct=100, detail="Starting SumoServe", done=True)

    def _find(self, model: dict, folder: Path) -> dict:
        if not folder.is_dir():
            raise RuntimeError(f"The folder {folder} does not exist.")
        found = {}
        cands = [p for ext in ("*.gguf", "*.sumoserve") for p in folder.rglob(ext) if p.is_file()]
        for f in model["files"]:
            same = [p for p in cands if p.stat().st_size == f["bytes"]]
            named = [p for p in same if p.name == f["name"]]
            pick = (named or same or [None])[0]
            if pick is None:
                raise RuntimeError(f"{f['name']} ({f['bytes'] / 1e9:.1f} GB) is not in {folder}.")
            found[f["role"]] = str(pick)
        return found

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
                self.set(pct=100 * (b + size) / total, detail=f"Checking {f['name']}: {100 * done / size:.0f}%")
            out[f["role"]] = str(download.fetch(models.url(model, f), into / f["name"], f["bytes"], f["sha256"],
                                                progress=prog, stop=lambda: self._stop, checking=checking))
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
                               stdout=lf, stderr=subprocess.STDOUT, stdin=subprocess.DEVNULL, creationflags=NO_WINDOW)
        if r.returncode != 0:
            raise RuntimeError(f"{what} failed (exit {r.returncode}); details in {log}")

    def _prepare(self, model: dict, files: dict, prep: Path) -> dict:
        run = SimpleNamespace(step=lambda words, pct: self.set(detail=words, pct=pct), tool=self._run_tool, server=paths.SERVER_DIR,
                              log=paths.LOGS / "setup.log")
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
            got = components.get([cid], progress=prog, stop=lambda: self._stop)
        except (OSError, ValueError):
            if not have:
                raise
            return                               # the one here goes on; the next check tries again
        if not got and not have:
            raise RuntimeError(f"The engine for {model['title']} is not on this PC. A SumoServe update brings it.")


def ready() -> bool:
    info = settings.setup_info()
    prep = info.get("prepared") or {}
    family = models.FAMILIES.get(prep.get("family", "qwen4"))       # an older record has no "family": Qwen4
    return bool(info.get("done") and family and family.ready(prep, info.get("files") or {}))
