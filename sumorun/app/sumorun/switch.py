# Copyright Efficiency Solutions LLC. Licensed under the PolyForm Shield License 1.0.0 (see LICENSE.md).
"""Choose another model, or check the files of this one. Both only change the setup record and ask
for a restart: the host then runs the setup page (setup_flow), which downloads what is missing, checks every file's
SHA-256 and prepares the model, with its progress on the page. A model prepared before is ready again in seconds:
each model keeps its prepared files in its own folder (models.prep_dir_for), and files already on the PC are used
where they are, never fetched twice."""
import json
from pathlib import Path

from . import models, paths, settings


def _on_disk(model: dict, info: dict) -> dict:
    """role -> path of each of the model's files already on the PC (same name and size): the folders the files of
    the current model are in, the download folder and the person's own model folder."""
    dirs = [Path(p).parent for p in (info.get("files") or {}).values() if p]
    dirs += [Path(info.get("model_dir") or paths.DATA_DIR / "models")]
    if info.get("model_folder"):
        dirs.append(Path(info["model_folder"]))
    found = {}
    for f in model["files"]:
        for d in dirs:
            p = d / f["name"]
            if p.is_file() and p.stat().st_size == f["bytes"]:
                found[f["role"]] = str(p)
                break
    # then those folders and the folders beside them, two levels down (models\\<family>\\<build>\\file): another model
    # kept in the person's folder or next to the current one is used where it is, never downloaded again. The folder
    # itself is searched too, not only its parent (a chosen folder can hold <family>\\<build>\\<shard>)
    roots = list(dict.fromkeys(r for d in dirs if d.is_dir() for r in (d, d.parent)))
    for f in model["files"]:
        if f["role"] in found:
            continue
        for root in roots:
            hit = next((p for pat in (f["name"], f"*/{f['name']}", f"*/*/{f['name']}") for p in root.glob(pat)
                        if p.is_file() and p.stat().st_size == f["bytes"]), None)
            if hit is not None:
                found[f["role"]] = str(hit)
                break
    return found


def use(model_id: str) -> dict:
    info = settings.setup_info()
    if not models.offered(model_id, info.get("model") or models.DEFAULT, info.get("hardware")):
        raise ValueError(f"SumoServe has no model {model_id!r}")
    model = models.CATALOG[model_id]
    current = info.get("model") or models.DEFAULT
    base = Path(info.get("prep_base") or (info.get("prep_dir") if current == models.DEFAULT else "")
                or paths.DATA_DIR / "prepared")
    files = _on_disk(model, info)
    source = info.get("model_source")
    if len(files) < len(model["files"]):
        source = "download"                  # what is missing comes from Hugging Face, checked file by file
    return settings.save_setup(model=model_id, files=files, prepared={}, done=False, model_source=source,
                               model_entry=models.feed_entry(model_id),
                               prep_base=str(base), prep_dir=str(models.prep_dir_for(model_id, base)),
                               switched_from=current)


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


def remove(model_id: str) -> dict:
    """Take a model off this PC (the Remove button): its downloaded files and its prepared folder.
    Deleted only inside SumoServe's own folders: the download folder and the prepared folder. A file in the person's
    own model folder is never deleted (unless that folder is SumoServe's own), a file another model on this PC also
    uses stays (the shared second shards, the picture reader), and the running model cannot be removed."""
    import shutil
    info = settings.setup_info()
    current = info.get("model") or models.DEFAULT
    model = models.CATALOG.get(model_id)
    if model is None:
        raise ValueError(f"SumoServe has no model {model_id!r}")
    if model_id == current:
        raise ValueError(f"{model['build_title']} is the model running. Switch to another model first.")
    data = paths.DATA_DIR.resolve()
    ours = [(data / "models").resolve()] + ([Path(info["model_dir"]).resolve()] if info.get("model_dir") else [])
    theirs = Path(info["model_folder"]).resolve() if info.get("model_folder") else None
    if theirs is not None and _inside(theirs, data):
        theirs = None                            # the person pointed at SumoServe's own folder: it is still ours
    base = Path(info.get("prep_base") or (info.get("prep_dir") if current == models.DEFAULT else "")
                or paths.DATA_DIR / "prepared").resolve()
    keep = {str(Path(p).resolve()) for p in (info.get("files") or {}).values() if p}
    for oid, other in models.CATALOG.items():
        if oid == model_id:
            continue
        have = _on_disk(other, info)
        if oid == current or len(have) == len(other["files"]) or models.is_prepared(other, models.prep_dir_for(oid, base)):
            keep |= {str(Path(p).resolve()) for p in have.values()}
    freed, gone, count = 0, set(), 0
    for p in _on_disk(model, info).values():
        q = Path(p).resolve()
        if str(q) in keep or not any(_inside(q, d) for d in ours) or (theirs is not None and _inside(q, theirs)):
            continue
        freed += q.stat().st_size
        q.unlink()
        gone |= {str(Path(p)), str(q)}
        count += 1
        for d in q.parents:                      # models\<family>\<build>\ left empty
            if any(d != o and _inside(d, o) for o in ours) and not any(d.iterdir()):
                d.rmdir()
            else:
                break
    prep = models.prep_dir_for(model_id, base).resolve()
    if prep.is_dir() and _inside(prep, base):
        if prep != base:
            items = [prep]
        elif _inside(base, data):                # the default model's prepared files sit in the base folder itself
            items = [c for c in base.iterdir() if c.name not in models.CATALOG]
        else:
            items = []
        for c in items:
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
    return {"id": model_id, "title": model["build_title"], "freed_gb": round(freed / 1e9, 1), "files": count}
