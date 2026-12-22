# Copyright Efficiency Solutions LLC. Licensed under the PolyForm Shield License 1.0.0 (see LICENSE.md).
"""First start: check the PC, get the model files (found on the PC or downloaded), check every file's SHA-256,
prepare the files the engine reads, pick the settings for this PC. Each step is skipped when its result is there.

Progress goes to a dict the setup page polls ({"step", "steps", "detail", "pct", "error", "done"}).
The model's own preparation is the engine's (tools/qwen4_split_gguf.py, tools/iq_pack.py, tools/qwen4_mtp_rt.py,
sumoserve_control.qwen4_family.write_uniform_profile), with the draft layer cut from the model's own file (no download).
"""
import json
import os
import shutil
import subprocess
import sys
import threading
import time
from pathlib import Path

from . import download, hardware, models, paths, settings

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
        model = models.CATALOG[info.get("model", models.DEFAULT)]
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
        if model["family"] == "qwen3.8-flash-next":
            return self._prepare_fn(model, files, prep)
        if model["family"] == "inkling-2-mini":
            return self._prepare_ink(model, files, prep)
        sys.path.insert(0, str(paths.SERVER_DIR))
        from sumoserve_control import qwen4_family as q  # the engine's own model rules
        prep.mkdir(parents=True, exist_ok=True)
        trunk, pack, mtp, profile = prep / "trunk40.gguf", prep / "pack", prep / "mtp-rt-blk40", prep / "expert-profile-40x256.bin"
        if not trunk.is_file():
            self.set(detail="The model's main layers (about 20 GB, a few minutes)", pct=5)
            tmp = trunk.with_name(trunk.name + ".part")
            self._run_tool(["tools/qwen4_split_gguf.py", "--gguf", files["shard1"], "--out", tmp,
                            *q.gguf_split_args(model["quant"])], "the main layers")
            os.replace(tmp, trunk)
        if not ((pack / "native_experts.txt").is_file() and (pack / "tokenizer" / "vocab.json").is_file()):
            self.set(detail="The experts' index and the tokenizer", pct=55)
            self._run_tool(["tools/iq_pack.py", "--gguf", trunk, "--out", pack, "--compat-bf16"], "the experts' index")
        mtp_ok = (mtp / "dense.bin").is_file()
        if not mtp_ok:
            self.set(detail="The draft layer, from the model's own file", pct=80)
            try:
                self._run_tool(["tools/qwen4_mtp_rt.py", "--gguf", files["shard1"], "--out", mtp, "--experts", "native"],
                               "the draft layer")
                shutil.copyfile(paths.SERVER_DIR / "data" / "draft_vocab.bin", mtp / "draft_vocab.bin")
                mtp_ok = True
            except (RuntimeError, OSError):
                shutil.rmtree(mtp, ignore_errors=True)      # the model runs without it (slower writing)
        if not profile.is_file():
            q.write_uniform_profile(profile, 40, 256, backend="cuda")
        self.set(pct=100, detail="Prepared")
        return {"trunk": str(trunk), "pack": str(pack), "profile": str(profile), "mtp": str(mtp) if mtp_ok else "",
                "quant": model["quant"], "family": "qwen4"}

    def _prepare_fn(self, model: dict, files: dict, prep: Path) -> dict:
        """Qwen3.8-Flash-Next: the experts' index and tokenizer from its shards (the engine's own
        iq_pack.py); the engine reads the experts from the shards where they are. A pack made before is used as is."""
        pack = models.pack_dir(model, prep)
        if not models.is_prepared(model, prep):
            prep.mkdir(parents=True, exist_ok=True)
            self.set(detail="The experts' index and the tokenizer", pct=10)
            self._run_tool(["tools/iq_pack.py", "--gguf", files["shard1"], "--out", pack], "the experts' index")
        self.set(pct=100, detail="Prepared")
        return {"pack": str(pack), "quant": model["quant"], "family": model["family"]}


    def _prepare_ink(self, model: dict, files: dict, prep: Path) -> dict:
        """Inkling-2-Mini: only the tokenizer, from the model file's own manifest (its chat template) and the word list
        downloaded beside it (the engine's tools/inkling_tokenizer.py); the engine reads the model and its picture reader
        where they are."""
        tok = models.pack_dir(model, prep) / "tokenizer"
        if not (tok / "vocab.json").is_file():
            self.set(detail="The tokenizer", pct=20)
            prep.mkdir(parents=True, exist_ok=True)
            self._run_tool(["-c", "import sys; sys.path.insert(0, 'tools'); import inkling_tokenizer as t; "
                                  "t.convert_manifest(t.read_manifest(sys.argv[1]), sys.argv[2], tokenizer_json_path=sys.argv[3])",
                            files["shard1"], tok, files["tokenizer"]],
                           "the tokenizer")
            if not (tok / "vocab.json").is_file():
                raise RuntimeError(f"the tokenizer was not written to {tok}; details in {paths.LOGS / 'setup.log'}")
        self.set(pct=100, detail="Prepared")
        return {"tokenizer": str(tok), "quant": model["quant"], "family": model["family"]}


def ready() -> bool:
    info = settings.setup_info()
    prep = info.get("prepared") or {}
    files = info.get("files") or {}
    # Qwen4 reads its trunk; Flash-Next its pack (an older prepared record has no "family": Qwen4);
    # Inkling-2-Mini its tokenizer and its one model file (no shard 2)
    fam = prep.get("family", "qwen4")
    if fam == "inkling-2-mini":
        return bool(info.get("done") and prep.get("tokenizer") and Path(prep["tokenizer"]).exists()
                    and files.get("shard1") and Path(files["shard1"]).is_file())
    main = prep.get("trunk") if fam == "qwen4" else prep.get("pack")
    return bool(info.get("done") and main and Path(main).exists()
                and files.get("shard2") and Path(files["shard2"]).is_file())
