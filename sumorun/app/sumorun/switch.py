# Copyright Efficiency Solutions LLC. Licensed under the PolyForm Shield License 1.0.0 (see LICENSE.md).
"""The model in use and where the models are. Choose another one, or check the files of this one: both only change the
setup record and ask for a restart; the host then runs the setup page (setup_flow), which downloads what is missing,
checks every file's SHA-256 and prepares the model, with its progress on the page. A model prepared before is ready
again in seconds: each model keeps its prepared files in its own folder (prep_dir), and files already on the PC are
used where they are, never fetched twice.

Folders: SumoServe downloads into one (model_dir) and keeps the prepared copies beside it (prep_base); the ones used
before (model_dirs, prep_bases) and the person's own folders (model_folder, model_folders) are still searched."""
import json
import os
import shutil
import time
from pathlib import Path

from . import models, paths, settings

SMALL = models.SMALL

def default_dir() -> Path:
    return paths.DATA_DIR / "models"


def prep_base_for(folder: Path) -> Path:
    """The prepared copies are as large as the downloads: they go to the same drive."""
    return paths.DATA_DIR / "prepared" if folder == default_dir() else folder / "prepared"


def _unique(folders) -> list:
    return list(dict.fromkeys(Path(f) for f in folders if f))


def own_folders(info: dict) -> list:
    """The folders SumoServe downloads into: the one in use first."""
    return _unique([info.get("model_dir") or default_dir(), *(info.get("model_dirs") or []), default_dir()])


def their_folders(info: dict) -> list:
    """The folders the person pointed SumoServe at."""
    return _unique([info.get("model_folder"), *(info.get("model_folders") or [])])


def prep_bases(info: dict) -> list:
    """The folders the prepared copies are in: the one in use first."""
    first = info.get("prep_base") or (info.get("prep_dir") if (info.get("model") or models.DEFAULT) == models.DEFAULT else "")
    return _unique([first, *(info.get("prep_bases") or []), paths.DATA_DIR / "prepared"])


def prep_dir(model_id: str, info: dict) -> Path:
    """Where the model is prepared, else where it will be."""
    dirs = [models.prep_dir_for(model_id, b) for b in prep_bases(info)]
    return next((d for d in dirs if models.is_prepared(models.CATALOG[model_id], d)), dirs[0])


def current(info: dict) -> str | None:
    """The model in use, or the one being set up; None until one is chosen."""
    return None if info.get("later") else info.get("model") or models.DEFAULT


def typed_folder(path: str) -> Path:
    return Path(os.path.expandvars(str(path or "").strip().strip('"'))).expanduser()


def usable_folder(path: str) -> Path:
    """The folder a person chose, made when it is new; ValueError in words when it cannot be used."""
    p = typed_folder(path)
    if not p.is_absolute():
        raise ValueError(f"Enter a full folder path, for example {Path.home() / 'Models'}.")
    try:
        p.mkdir(parents=True, exist_ok=True)
        probe = p / ".sumoserve-write-test"
        probe.write_bytes(b"")
        probe.unlink()
    except OSError as e:
        raise ValueError(f"SumoServe cannot write to {p}: {e.strerror or e}. Choose another folder.") from None
    return p


def _download_to(info: dict, folder: Path) -> dict:
    base = prep_base_for(folder)
    return {"model_dir": str(folder), "model_dirs": [str(d) for d in own_folders(info) if d != folder],
            "prep_base": str(base), "prep_bases": [str(b) for b in prep_bases(info) if b != base]}


def _look_in(info: dict, folders: list) -> dict:
    """The folders join the person's, but for SumoServe's own."""
    mine = own_folders(info)
    return {"model_folder": str(folders[0]),
            "model_folders": [str(d) for d in _unique([*folders[1:], *their_folders(info)]) if d != folders[0] and d not in mine]}


def set_download_folder(path: str) -> dict:
    """Where the next models go; the ones on this PC stay where they are and stay listed."""
    return settings.save_setup(**_download_to(settings.setup_info(), usable_folder(path)))


def choose(source: str, folder: str = "", model_id: str = "", prepared: str = "", first: bool = False) -> bool:
    """The model and its source, from the setup page or the installer (first=True: only while no model is set up).
    source: download, folder (files the person has) or ask (nothing chosen: the setup page asks)."""
    info = settings.setup_info()
    if first and (info.get("done") or info.get("prepared") or info.get("switched_from")):
        return False
    new = {**info, "model_source": None if source == "ask" else source, "later": False}
    if model_id in models.CATALOG:
        new.update(model=model_id, model_entry=models.feed_entry(model_id), files={}, prepared={}, done=False)
    if folder and source == "folder":
        new.update(_look_in(info, [Path(folder)]))
        base = prep_base_for(Path(folder))       # the prepared copy goes to the drive the person's files are on
        try:
            usable_folder(str(base))
            new.update(prep_base=str(base), prep_bases=[str(b) for b in prep_bases(info) if b != base])
        except ValueError:                       # a folder that is only read
            pass
    elif folder and Path(folder) != own_folders(info)[0]:
        new.update(_download_to(info, Path(folder)))
    new.update(prep_base=prepared or str(prep_bases(new)[0]))
    settings.save_setup(**{**new, "prep_dir": str(prep_dir(new.get("model") or models.DEFAULT, new))})
    return True


def on_disk(model: dict, info: dict) -> dict:
    """role -> path of each of the model's files already on the PC (same name and size): the folders the files of
    the current model are in, the download folders and the person's own model folders."""
    dirs = _unique([Path(p).parent for p in (info.get("files") or {}).values() if p] + own_folders(info) + their_folders(info))
    found = {}
    for f in model["files"]:
        hit = next((p for d in dirs for n in sorted(models.file_names(f), key=lambda n: n != f["name"])
                    if (p := d / n).is_file() and p.stat().st_size == f["bytes"]), None)
        if hit is not None:
            found[f["role"]] = str(hit)
    # then those folders and the folders beside them, two levels down (models\\<family>\\<build>\\file): another model
    # kept in the person's folder or next to the current one is used where it is, never downloaded again. The folder
    # itself is searched too, not only its parent (a chosen folder can hold <family>\\<build>\\<shard>)
    roots = list(dict.fromkeys(r for d in dirs if d.is_dir() for r in (d, d.parent)))
    for f in model["files"]:
        if f["role"] in found:
            continue
        for root in roots:
            hit = next((p for n in models.file_names(f) for pat in (n, f"*/{n}", f"*/*/{n}") for p in root.glob(pat)
                        if p.is_file() and p.stat().st_size == f["bytes"]), None)
            if hit is not None:
                found[f["role"]] = str(hit)
                break
    return found


def complete(model: dict, have: dict) -> bool:
    """The model's own files are here; a small one that goes with them (tokenizer, template) SumoServe gets itself."""
    large = [f for f in model["files"] if f["bytes"] >= SMALL] or model["files"]
    return all(f["role"] in have for f in large)


def scan(folder: Path) -> dict:
    """size -> the model files of that size in a folder and all below it."""
    by_size: dict = {}
    names_used = {f["name"] for m in models.CATALOG.values() for f in m["files"]}
    for d, _, names in os.walk(folder):
        for n in names:
            if n in names_used or n.lower().endswith((".gguf", ".sumoserve")):
                p = Path(d) / n
                try:
                    by_size.setdefault(p.stat().st_size, []).append(p)
                except OSError:
                    continue
    return by_size


def match(model: dict, by_size: dict, renamed: bool = True) -> dict:
    """role -> path of the model's files in a scan(), by size and name; renamed: a file of that size under another
    name counts too (its SHA-256 is checked before it is used)."""
    got = {}
    for f in model["files"]:
        same = by_size.get(f["bytes"], [])
        hit = next((p for p in same if p.name in models.file_names(f)), same[0] if same and renamed else None)
        if hit is not None:
            got[f["role"]] = str(hit)
    return got


def connect_folder(path: str) -> list:
    """Look for models in a folder the person has; the complete ones join the list. Their ids."""
    folder = typed_folder(path)
    if not folder.is_dir():
        raise ValueError(f"The folder {folder} does not exist.")
    info, by_size = settings.setup_info(), scan(folder)
    found = {}
    for mid, m in models.CATALOG.items():
        if models.offered(mid, hw=info.get("hardware"), here=True):
            got = match(m, by_size, renamed=False)
            if complete(m, got):
                found[mid] = got
    if not found:
        raise ValueError(f"No model that SumoServe runs is in {folder}. All its large files must be there.")
    settings.save_setup(**_look_in(info, _unique([folder, *(Path(p).parent for got in found.values() for p in got.values())])))
    return list(found)


def note_fetched(path) -> None:
    """SumoServe downloaded this file: Remove may delete it, also from a folder the person chose."""
    info = settings.setup_info()
    have = info.get("fetched") or []
    if str(path) not in have:
        settings.save_setup(fetched=[*(p for p in have if Path(p).is_file()), str(path)])
    left = [w for w in info.get("removing") or [] if str(path) not in w["files"]]
    if left != (info.get("removing") or []):                             # downloaded again: no longer to be deleted
        settings.save_setup(removing=left)


def _drive(p: Path) -> Path:
    while not p.exists() and p.parent != p:
        p = p.parent
    return p


def space_problem(model: dict, info: dict, have: dict) -> str | None:
    """Why the model does not fit on the chosen drives (its download, and the copy SumoServe prepares), or None."""
    into, prep = own_folders(info)[0], prep_dir(model["id"], info)
    need: dict = {}
    for f in model["files"]:
        if f["role"] not in have:
            part = into / (f["name"] + ".part")
            size = f["bytes"] - (part.stat().st_size if part.is_file() else 0)
            need[into] = need.get(into, 0) + size
    if not models.is_prepared(model, prep):
        need[prep] = need.get(prep, 0) + int(model["prepared_gb"] * 1e9)
    drives: dict = {}
    for folder, size in need.items():
        at = _drive(folder)
        if not at.exists():
            return f"The drive of {folder} is not on this computer. Choose another folder."
        dev = at.stat().st_dev
        drives[dev] = (at, drives.get(dev, (at, 0))[1] + size)
    for at, size in drives.values():
        free = shutil.disk_usage(at).free
        if free < size + (2 << 30):
            return (f"Not enough space on {at.drive or 'the disk'}: {model['title']} {model['build_title']} needs {size / 1e9:.0f} GB, "
                    f"{free / 1e9:.0f} GB is free. Choose a folder on another drive, or a smaller model.")
    return None


def use(model_id: str) -> dict:
    return settings.save_setup(**_chosen(model_id, settings.setup_info()))


def _chosen(model_id: str, info: dict) -> dict:
    """The setup record's changes when this model becomes the one in use."""
    model = models.CATALOG.get(model_id)
    files = on_disk(model, info) if model else {}
    if not model or not models.offered(model_id, current(info), info.get("hardware"), here=complete(model, files)):
        raise ValueError(f"SumoServe has no model {model_id!r}")
    source = info.get("model_source")
    if len(files) < len(model["files"]):
        source = "download"                  # what is missing comes from Hugging Face, checked file by file
    left = [w for w in info.get("removing") or [] if w["id"] != model_id]     # chosen again before its removal ended: it stays
    return dict(model=model_id, files=files, prepared={}, done=False, later=False, removing=left,
                model_source=source or "folder", model_entry=models.feed_entry(model_id),
                prep_base=str(prep_bases(info)[0]), prep_dir=str(prep_dir(model_id, info)),
                switched_from=current(info))


def verify() -> dict:
    """Check every file of the current model again (the cache of checked files is cleared for them)."""
    info = settings.setup_info()
    cache_p = paths.RUN_DIR / "verified.json"
    try:
        cache = json.loads(cache_p.read_text())
    except (OSError, ValueError):
        cache = {}
    mine = {str(Path(p)) for p in (info.get("files") or {}).values() if p}
    cache = {k: v for k, v in cache.items() if k.split("|")[0] not in mine}
    paths.RUN_DIR.mkdir(parents=True, exist_ok=True)
    cache_p.write_text(json.dumps(cache, indent=1))
    return settings.save_setup(done=False)


def _inside(p: Path, folder: Path) -> bool:
    try:
        p.relative_to(folder)
        return True
    except ValueError:
        return False


def _size(p: Path) -> int:
    if p.is_file():
        return p.stat().st_size
    return sum(f.stat().st_size for f in p.rglob("*") if f.is_file())


def next_model(info: dict, but: str | None = None) -> str | None:
    """The model SumoServe goes on with when the one in use is removed: another one that is ready on this PC, or None."""
    but = but or current(info)
    return next((mid for mid, m in models.CATALOG.items() if mid != but and models.offered(mid, hw=info.get("hardware"), here=True)
                 and complete(m, on_disk(m, info)) and models.is_prepared(m, prep_dir(mid, info))), None)


def _to_delete(model: dict, info: dict, stays: str | None) -> dict:
    """What Remove deletes of a model while `stays` is the model in use.
    Only inside SumoServe's own folders: the download folder and the prepared folder. A file in the person's own model
    folder is never deleted (unless that folder is SumoServe's own), and a file another model on this PC also uses
    stays (the shared second shards, the picture reader)."""
    data = paths.DATA_DIR.resolve()
    ours = [d.resolve() for d in own_folders(info)]
    # the person pointed at SumoServe's own folder: it is still ours
    theirs = [d for d in (f.resolve() for f in their_folders(info)) if not _inside(d, data)]
    fetched = {str(Path(p).resolve()) for p in info.get("fetched") or []}
    prep = prep_dir(model["id"], info).resolve()
    base = next(b for b in (p.resolve() for p in prep_bases(info)) if prep == b or prep.parent == b)
    in_use = (info.get("files") or {}).values() if model["id"] != current(info) else ()
    keep = {str(Path(p).resolve()) for p in in_use if p}
    for oid, other in models.CATALOG.items():
        if oid == model["id"]:
            continue
        have = on_disk(other, info)
        if oid == stays or complete(other, have) or models.is_prepared(other, prep_dir(oid, info)):
            keep |= {str(Path(p).resolve()) for p in have.values()}
    files = [p for p in on_disk(model, info).values() if (q := str(Path(p).resolve())) not in keep and (
        q in fetched or any(_inside(Path(q), d) for d in ours) and not any(_inside(Path(q), t) for t in theirs))]
    folders = []
    if prep.is_dir():
        if prep != base:
            folders = [prep]
        elif _inside(base, data):                # the default model's prepared files sit in the base folder itself
            folders = [c for c in base.iterdir() if c.name not in models.CATALOG]
    return {"id": model["id"], "title": model["build_title"], "files": files, "prepared": [str(c) for c in folders],
            "ours": [str(d) for d in ours]}


def _delete(what: dict) -> dict:
    """Delete what _to_delete() named; what is gone already is passed over."""
    ours = [Path(d) for d in what["ours"]]
    freed, gone, count = 0, set(), 0
    for p in what["files"]:
        q = Path(p).resolve()
        if not q.is_file():
            continue
        size = q.stat().st_size
        q.unlink()
        freed += size
        gone |= {str(Path(p)), str(q)}
        count += 1
        for d in q.parents:                      # models\<family>\<build>\ left empty
            if any(d != o and _inside(d, o) for o in ours) and not any(d.iterdir()):
                d.rmdir()
            else:
                break
    for c in (Path(p) for p in what["prepared"]):
        if c.exists():
            freed += _size(c)
            shutil.rmtree(c) if c.is_dir() else c.unlink()
    if gone:                                     # the cache of checked files forgets them
        cache_p = paths.RUN_DIR / "verified.json"
        try:
            cache = json.loads(cache_p.read_text())
        except (OSError, ValueError):
            cache = {}
        cache = {k: v for k, v in cache.items() if k.rsplit("|", 2)[0] not in gone}
        paths.RUN_DIR.mkdir(parents=True, exist_ok=True)
        cache_p.write_text(json.dumps(cache, indent=1))
    return {"id": what["id"], "title": what["title"], "freed_gb": round(freed / 1e9, 1), "files": count}


def remove(model_id: str) -> dict:
    """Take a model off this PC (the Remove button): its downloaded files and its prepared folder (_to_delete).
    The model in use: its engine holds the files open, so SumoServe first goes on with another model that is ready here,
    or with none, and the server starts again ("restarting"); the app deletes the files between the two (finish_removal)."""
    info = settings.setup_info()
    model = models.CATALOG.get(model_id)
    if model is None:
        raise ValueError(f"SumoServe has no model {model_id!r}")
    if model_id != current(info):
        return _delete(_to_delete(model, info, current(info)))
    then = next_model(info)
    what = _to_delete(model, info, then)
    if then:                                     # one write: a click that fails changes nothing
        new = _chosen(then, info)
        settings.save_setup(**{**new, "removing": [*new["removing"], what], "switched_from": None})
    else:
        settings.save_setup(removing=[*(info.get("removing") or []), what], model=None, model_entry=None, model_source=None, prepared={}, files={},
                            prep_base=str(prep_bases(info)[0]), prep_dir=None, switched_from=None, done=False, later=True)
    return {"id": model_id, "title": model["build_title"], "restarting": True, "next": then}


def finish_removal(wait: float = 30.0) -> list:
    """Delete the models that were in use when Remove was clicked, once their server has ended; what was deleted. A file
    an engine still holds is tried again for `wait` seconds, then at SumoServe's next start."""
    done, end = [], time.monotonic() + wait
    while todo := settings.setup_info().get("removing"):
        try:
            done.append(_delete(todo[0]))
        except OSError:
            if time.monotonic() >= end:
                raise
            time.sleep(0.5)
            continue
        settings.save_setup(removing=todo[1:])
    return done
