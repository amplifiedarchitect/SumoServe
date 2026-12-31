# Copyright Efficiency Solutions LLC. Licensed under the PolyForm Shield License 1.0.0 (see LICENSE.md).
"""The models SumoServe offers: catalog.json, the approved list, with each build's pinned files from its family's module
(families/<family>.py in the server folder). Every file, downloaded or found on the PC, is checked against those pins
before it is used. A row shows "Not yet" until it was tested on SumoServe (catalog.json's "tested").

models.json, the signed feed (feeds.py), adds builds of these families without a new SumoServe, each with its own pins.
An entry for a family (or a version) this SumoServe does not run is only named: a SumoServe update brings it (later()).
"""
import importlib
import json
import sys
from pathlib import Path

from . import __version__, components, feeds, hardware, paths, settings

HF_HOST = "https://huggingface.co"
CATALOG_FILE = Path(__file__).resolve().parent / "catalog.json"
DEFAULT = "qwen4-35b-a3b"
MAC_DEFAULT = "qwen4-35b-a3b-ud-q2_k_xl"     # a Mac reads experts from its SSD: the smallest build is the fastest
SMALL = 100 << 20                   # a tokenizer or a template: the same name in every model
FAMILIES: dict = {}                 # id -> module, as the server folder in use brings them
CATALOG: dict = {}
_SHIPPED: dict = {}
_FEED: list = []                    # the feed's entries, as last read
_from: Path | None = None           # the server folder the families came from


def load() -> None:
    """Read the families of the server folder in use, then the lists again. In the source tree: terminal/."""
    global _from
    source = Path(__file__).resolve().parents[3] / "terminal"
    d = next((d for d in (paths.SERVER_DIR, source) if (d / "families" / "__init__.py").is_file()), paths.SERVER_DIR)
    if _from not in (None, d):                             # the folder used before makes way, with all its modules
        for name in [n for n in sys.modules if n.partition(".")[0] in ("families", "sumoserve_control")]:
            del sys.modules[name]
        sys.path[:] = [p for p in sys.path if p != str(_from)]
    _from = d
    if str(d) not in sys.path:
        sys.path.insert(0, str(d))
    importlib.invalidate_caches()
    import families
    if families.API != components.API:
        raise RuntimeError(f"the server folder {d} is made for another SumoServe")
    found = families.load()
    FAMILIES.clear()
    FAMILIES.update(found)
    data = json.loads(CATALOG_FILE.read_text(encoding="utf-8"))
    _SHIPPED.clear()
    _SHIPPED.update({e["id"]: _resolve(e, e.get("card_gib", data["card_gib"])) for e in data["models"]})
    refresh()


def _row(entry: dict) -> dict:
    """What every row shows of its family."""
    family = entry.get("family", "qwen4")
    f = FAMILIES[family].INFO
    return {"family": family, "family_title": f["title"], "maker": f["maker"], "size": f["size"],
            "good_at": f["good_at"], "engine": f["engine"], "uncensored": bool(entry.get("uncensored")),
            "memory_gb": entry.get("memory_gb"), "description": f"{f['about']} {entry['summary']}"}


def _resolve(entry: dict, card_gib: float) -> dict:
    if sys.platform == "darwin":
        entry = {**entry, **entry.get("mac", {})}          # what a Mac's list says of it
    family = FAMILIES[entry.get("family", "qwen4")]
    return {"id": entry["id"], "title": family.INFO["title"], "quant": entry["build"], "group": entry["group"],
            "summary": entry["summary"], "license": family.INFO["license"], "fits_card_gib": card_gib, "card_gib": card_gib,
            "tested": entry.get("tested"), "beta": bool(entry.get("beta")), "card_compute": entry.get("card_compute"), "newer": entry.get("newer"), "known_issues": list(entry.get("known_issues") or []),
            **family.build(entry["build"]), **({"backends": entry["backends"]} if entry.get("backends") else {}), **_row(entry)}


def _runs(e: dict) -> bool:
    return e["family"] in FAMILIES and feeds.version(e["needs_app"]) <= feeds.version(__version__)


def _from_feed(e: dict) -> dict:
    """A feed entry as a catalog row (the feed's schema has checked every field)."""
    return {"quant": e["build"], "beta": False, "card_compute": None, "newer": None, "backends": None,
            **{k: e[k] for k in ("id", "title", "group", "build_title", "summary", "license", "repo", "revision", "page", "files",
                                 "prepared_gb", "fits_card_gib", "bits_per_weight", "card_gib", "tested", "known_issues")},
            **_row(e)}


def refresh() -> None:
    """Read the kept feed again: its builds join CATALOG. A model this install tested itself keeps its own pins, and
    the model in use stays listed after the feed drops it (settings keep its entry)."""
    _FEED[:] = (feeds.kept("models") or {}).get("models", [])
    entries = {e["id"]: e for e in _FEED if _runs(e)}
    mine = settings.setup_info().get("model_entry")
    if mine and mine["id"] not in entries and _runs(mine):
        entries[mine["id"]] = mine
    new = {**_SHIPPED, **{i: _from_feed(e) for i, e in entries.items() if not (_SHIPPED.get(i) or {}).get("tested")}}
    CATALOG.update(new)
    for gone in set(CATALOG) - set(new):
        CATALOG.pop(gone, None)


def feed_entry(model_id: str) -> dict | None:
    """The feed's entry behind a catalog row; None for a row that came with SumoServe."""
    if (_SHIPPED.get(model_id) or {}).get("tested"):
        return None
    return next((e for e in _FEED if e["id"] == model_id), None)


def published() -> list:
    """The feed's models this SumoServe runs, with their dates (the "now available" notice)."""
    return [e for e in _FEED if e["id"] in CATALOG and _runs(e)]


def later() -> list:
    """The feed's models that need a newer SumoServe."""
    return [e for e in _FEED if not _runs(e)]


def offered(model_id: str, current: str | None = None, hw: dict | None = None, here: bool = False) -> bool:
    """Listed to pick or download only once it ran on SumoServe (catalog "tested") or marked "beta", and only
    where this PC's card has an engine for it (hw = the setup's hardware), installed or in the components feed.
    A build made for newer cards ("card_compute") is listed on those only. The model a PC already runs stays usable.
    A build its maker has replaced ("newer" names the new one) is listed only where its files are (here)."""
    m = CATALOG.get(model_id)
    if not m or not (m["tested"] or m.get("beta") or model_id == current):
        return False
    if m.get("newer") and not (here or model_id == current):
        return False
    # a Mac's chip has no "cc"
    if hw and m.get("card_compute") and model_id != current and not any((g.get("cc") or [0])[0] >= m["card_compute"] for g in hw.get("gpus") or []):
        return False
    kind = hardware.engine_for(hw) if hw else None
    # "backends": the engines with code for the build's number formats
    if kind and m.get("backends") and (kind if kind in ("metal", "sycl", "hip") else "cuda") not in m["backends"]:
        return False
    return not hw or components.has_engine(m["family"], m["engine"], kind)


def first() -> str:
    """The model a new install starts with."""
    return MAC_DEFAULT if sys.platform == "darwin" and MAC_DEFAULT in CATALOG else DEFAULT


def replaces(model_id: str) -> str | None:
    """The older build this one is the new version of."""
    return next((i for i, m in CATALOG.items() if m.get("newer") == model_id), None)


def file_names(f: dict) -> set:
    """What a model's file is called on a PC: SumoServe's name for it, or the maker's own."""
    return {f["name"], f["remote"].rsplit("/", 1)[-1]} if f["bytes"] >= SMALL else {f["name"]}


def download_gb(model: dict) -> float:
    return round(sum(f["bytes"] for f in model["files"]) / 1e9, 1)


def url(model: dict, f: dict) -> str:
    return f"{HF_HOST}/{f.get('repo') or model['repo']}/resolve/{f.get('revision') or model['revision']}/{f['remote']}"


def hf_page(model: dict) -> str:
    """The page a list links to: the maker's own ("page") where the pack comes from somewhere else."""
    return f"{HF_HOST}/{model.get('page') or model['repo']}"


def is_prepared(model: dict, prep: Path) -> bool:
    return FAMILIES[model["family"]].prepared(model["quant"], prep)


def prep_dir_for(model_id: str, base: Path) -> Path:
    """Each model's prepared files in their own folder; an older install has the default model's in the base itself."""
    return base if model_id == DEFAULT and (base / "trunk40.gguf").is_file() else base / model_id


try:
    load()
except Exception as e:  # noqa: BLE001 - a damaged server folder: SumoServe.exe still starts, stops and updates (host._components)
    print("[sumo-run] models: the server folder cannot be read:", repr(e), flush=True)
