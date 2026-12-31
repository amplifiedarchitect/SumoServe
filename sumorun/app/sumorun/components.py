# Copyright Efficiency Solutions LLC. Licensed under the PolyForm Shield License 1.0.0 (see LICENSE.md).
"""A newer server folder or engine program without a new SumoServe (components.json, the third signed feed).

Ids: "server" (the whole server folder, its family modules included) and "engine-<family>-<cuda13|cuda12|sycl|hip|metal>" (one engine program;
NVIDIA's libraries stay in the installed engine folder). A version is this SumoServe's own plus a number (0.1.1.3), so a newer
SumoServe always goes before the components made for an older one.

On disk: DATA_DIR\\components\\<id>\\<version>\\ and state.json, per id: version (in use), before (the one it replaced), next
(downloaded, used from the next server start), trial (in use, not proven yet), bad (failed here, never used again).
A trial that fails goes back to the version before. While the server runs only the server writes the state; the app writes
it between two servers.
"""
import json
import os
import shutil
import threading
import zipfile
from pathlib import Path, PurePosixPath

from . import __version__, download, feeds, paths

API = 1                                      # the family modules' parts this app calls (families.API)
SWAP_CODE = 77                               # the server's exit code: start again with the components that wait
FOLDER = paths.DATA_DIR / "components"
STATE = FOLDER / "state.json"
DONE = ".checked"                            # written last: the folder is whole
MOST = 4 << 30                               # unpacked bytes of one component
_lock = threading.RLock()


# ---------------------------------------------------------------- the state
def state() -> dict:
    try:
        d = json.loads(STATE.read_text(encoding="utf-8"))
        return d if isinstance(d, dict) else {}
    except (OSError, ValueError):
        return {}


def _save(d: dict) -> None:
    feeds.write(STATE, json.dumps(d, indent=1).encode())


def _mine(v: str | None) -> bool:
    """A version made for this SumoServe."""
    return bool(v) and v.rpartition(".")[0] == __version__


def _here(cid: str, v: str | None) -> bool:
    return _mine(v) and (FOLDER / cid / v / DONE).is_file()


def folder(cid: str) -> Path | None:
    """The component in use, None = the installed one."""
    v = (state().get(cid) or {}).get("version")
    return FOLDER / cid / v if _here(cid, v) else None


def server_dir() -> Path:
    return folder("server") or paths.INSTALLED_SERVER


def engine_id(family: str, kind: str) -> str:
    return f"engine-{family}-{kind}"


def libraries(kind: str) -> Path:
    """The installed engine folder of a card kind: its programs, and the runtime files every engine program uses."""
    return {"cuda12": paths.ENGINE12_DIR, "sycl": paths.ENGINE_INTEL_DIR, "hip": paths.ENGINE_AMD_DIR}.get(kind, paths.ENGINE_DIR)


def engine(family: str, program: str, kind: str) -> Path:
    """The family's engine program; the family gives its Windows name."""
    return (folder(engine_id(family, kind)) or libraries(kind)) / f"{program.removesuffix('.exe')}{paths.EXE}"


def has_engine(family: str, program: str, kind: str) -> bool:
    """On this PC, or in the feed (setup_flow gets it when the model is chosen)."""
    return engine(family, program, kind).is_file() or newest(engine_id(family, kind)) is not None


# ---------------------------------------------------------------- the feed
def newest(cid: str) -> dict | None:
    """The feed's newest version of a component that this SumoServe can use and that has not failed here."""
    bad = (state().get(cid) or {}).get("bad") or []
    fit = [c for c in (feeds.kept("components") or {}).get("components", [])
           if c["id"] == cid and c["api"] == API and _mine(c["version"]) and c["version"] not in bad]
    return max(fit, key=lambda c: feeds.version(c["version"]), default=None)


def newer(cid: str) -> dict | None:
    """The feed's version when it is newer than the one here (in use or waiting)."""
    entry, rec = newest(cid), state().get(cid) or {}
    have = [feeds.version(v) for v in (rec.get("version"), rec.get("next")) if _here(cid, v)]
    return entry if entry and all(feeds.version(entry["version"]) > v for v in have) else None


def pack(e: dict) -> Path:
    return FOLDER / f"{e['id']}-{e['version']}.zip"


def get(cids: list, progress=None, stop=None) -> list:
    """Download what is newer, check it, unpack it; then all of it waits for the next server start, together: a server
    folder and the engine it needs never come one without the other."""
    entries = [e for e in map(newer, cids) if e]
    for e in entries:
        target = FOLDER / e["id"] / e["version"]
        if not (target / DONE).is_file():
            file = pack(e)
            if not (file.is_file() and download.sha256(file) == e["sha256"]):
                download.fetch(e["url"], file, e["bytes"], e["sha256"], progress=progress, stop=stop)
            try:
                unpack(file, target, e["id"])
            finally:
                file.unlink(missing_ok=True)
    if entries:
        with _lock:
            d = state()
            for e in entries:
                d.setdefault(e["id"], {})["next"] = e["version"]
            _save(d)
    return entries


def unpack(file: Path, target: Path, cid: str) -> None:
    tmp = target.with_name(target.name + ".tmp")
    shutil.rmtree(tmp, ignore_errors=True)
    with zipfile.ZipFile(file) as z:
        if sum(i.file_size for i in z.infolist()) > MOST:
            raise OSError(f"{file.name} is larger than a component can be")
        for i in z.infolist():
            p = PurePosixPath(i.filename)
            if p.is_absolute() or ".." in p.parts or "\\" in i.filename or ":" in i.filename:
                raise OSError(f"{file.name} names a file outside its folder")
        z.extractall(tmp)
    right = (tmp / "serve" / "server.py").is_file() and (tmp / "families" / "__init__.py").is_file() if cid == "server" \
        else any(p.name.startswith("sumoserve-engine") for p in tmp.iterdir())
    if not right:
        shutil.rmtree(tmp, ignore_errors=True)
        raise OSError(f"{file.name} is not a {cid} component")
    for p in tmp.glob("sumoserve-engine*"):
        p.chmod(0o755)                             # a zip read this way loses it
    (tmp / DONE).write_text("")
    shutil.rmtree(target, ignore_errors=True)
    os.replace(tmp, target)


# ---------------------------------------------------------------- swap, trial, back
def waiting() -> bool:
    return any(_here(c, r.get("next")) for c, r in state().items())


def apply() -> list:
    """Between two servers: what waits is used from now on, on trial. Folders no version needs are deleted."""
    with _lock:
        d, now = state(), []
        for cid, r in d.items():
            v = r.pop("next", None)
            if _here(cid, v) and v not in (r.get("bad") or []):
                r.update(before=r.get("version") if _here(cid, r.get("version")) else None, version=v, trial=True)
                now.append(f"{cid} {v}")
        if d:
            _save(d)
        if FOLDER.is_dir():
            for left in FOLDER.glob("*.zip"):              # a download that was cancelled
                left.unlink(missing_ok=True)
            for sub in [p for p in FOLDER.iterdir() if p.is_dir()]:
                r = d.get(sub.name) or {}
                for old in [p for p in sub.iterdir() if p.name not in (r.get("version"), r.get("before")) or not _mine(p.name)]:
                    shutil.rmtree(old, ignore_errors=True)
        return now


def on_trial(cid: str | None = None) -> bool:
    return any(r.get("trial") and _here(c, r.get("version")) and cid in (None, c) for c, r in state().items())


def passed(server: bool) -> None:
    """The server answered for a while (server), or the engine loaded the model: that component is proven."""
    with _lock:
        d = state()
        proven = [r for cid, r in d.items() if (cid == "server") == server and r.pop("trial", None)]
        if proven:
            _save(d)


def engine_on_trial() -> bool:
    return any(on_trial(cid) for cid in state() if cid != "server")


def roll_back(why: str, also: str = "") -> list:
    """Every component on trial (and `also`) goes back to the version before it and is not used again here."""
    with _lock:
        d, back = state(), []
        for cid, r in d.items():
            if (r.pop("trial", None) or cid == also) and r.get("version"):
                back.append(f"{cid} {r.get('version')}")
                r["bad"] = [*(r.get("bad") or []), r.pop("version", None)][-20:]
                if r.get("before"):
                    r["version"] = r["before"]
                r.pop("before", None)
        if back:
            _save(d)
            print(f"[sumo-run] components: {', '.join(back)} failed ({why}): the version before is back", flush=True)
        return back
