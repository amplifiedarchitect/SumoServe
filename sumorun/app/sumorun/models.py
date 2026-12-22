# Copyright Efficiency Solutions LLC. Licensed under the PolyForm Shield License 1.0.0 (see LICENSE.md).
"""The models SumoServe offers: catalog.json, the approved list, resolved against the engine's own pins.

Each entry names its family (FAMILIES; default qwen4). Qwen4's builds take their files, sizes, SHA-256 and Hugging Face
repo and revision from sumoserve_control/qwen4_family.py (the pins the engine's own install checks); Qwen3.8-Flash-Next's
from the engine's own pins (data/gguf_fingerprints.json and sumoserve_control/pictures.py, here as FN_BUILDS). Every
file, downloaded or found on the PC, is checked against them before it is used. Each family runs on its own engine
(the kernels are compiled for one model shape) and prepares its own files (setup_flow, runcfg). A row shows "Not yet"
until it was tested on SumoServe (catalog.json's "tested").
"""
import json
import sys
from pathlib import Path

from . import hardware, paths

HF_HOST = "https://huggingface.co"
CATALOG_FILE = Path(__file__).resolve().parent / "catalog.json"
ROLES = ("shard1", "shard2", "mmproj")            # what SumoServe reads (the draft layer is cut from shard 1)
# the picker's family rows (one row per family, its builds under it): name, maker, size, good at
FAMILIES = {
    "qwen4": {"title": "Qwen4-35B-A3B", "maker": "Alibaba (Qwen)", "size": "35B, 3B active", "good_at": "fast chat, code, pictures",
              "license": "Apache 2.0", "engine": "sumoserve-engine.exe",
              "about": "Alibaba's Qwen4 35B mixture-of-experts model (3B active per token): chat, code, tools and pictures."},
    "qwen3.8-flash-next": {"title": "Qwen3.8-Flash-Next", "maker": "Alibaba (Qwen)", "size": "125B, 6B active",
                           "good_at": "strongest answers, long reading", "license": "Apache 2.0",
                           "engine": "sumoserve-engine-fn.exe",
                           "about": "Alibaba's Qwen3.8-Flash-Next 125B mixture-of-experts model (6B active per token): "
                                    "chat, code, tools and pictures."},
    "inkling-2-mini": {"title": "Inkling-2-Mini", "maker": "Thinking Machines", "size": "looped mixture of experts",
                       "good_at": "small and quick, pictures", "license": "Thinking Machines' license (model page)",
                       "engine": "sumoserve-engine-inkling.exe",
                       "about": "Thinking Machines' Inkling-2-Mini, a looped mixture-of-experts model: chat, code, tools and pictures."},
}
FAMILY = FAMILIES["qwen4"]
FN_REPO, FN_REV = "ISTA-DASLab/Qwen3.8-Flash-Next-GSQ-RCO-GGUF", "ed59f92082b1e93c0e96d60a8b11aab089b52f09"
FN_MMPROJ = ("mmproj-Qwen3.8-Flash-Next-BF16.gguf", 907543008,
             "b1a82259702816a5330d7bd7607cd9676b11780e79ff7348c21103ff3ce49bd0")
# role -> (name, bytes, sha256); the pack SumoServe prepares from them (iq_pack.py) is ~1.4 GB
FN_BUILDS = {
    "Q2_0": {"title": "GSQ-RCO Q2_0", "bpw": 3.003, "pack_gb": 1.5, "files": {
        "shard1": ("Q2_0/Qwen3.8-Flash-Next-GSQ-RCO-Q2_0-00001-of-00002.gguf", 37623740192,
                   "69820c02ec7d0b45ef2ebb19d6620299db749fe2aded7f39f93c6b88b199b720"),
        "shard2": ("Q2_0/Qwen3.8-Flash-Next-GSQ-RCO-Q2_0-00002-of-00002.gguf", 28800138432,
                   "316b46f3a2dbd68c900f43136ab9449f9dcc3725dfd8c794847c204bc161e113"),
        "mmproj": FN_MMPROJ}},
}

# Inkling-2-Mini: its publisher's packs, at its publisher's address (sumoserve_control/inkling_family.py: sizes, SHA-256, the pinned commit);
# the engine is its own program (sumoserve-engine-inkling.exe) and reads the model and its picture reader itself
INK_REPO, INK_REV = "strata-engine/Inkling-2-Mini-Strata", "5623ceb47d7a01db827460ce1c23e7818a75661b"
INK_VISION = ("Inkling-2-Mini-Vision-v2.strata", 636551168, "34a176505276729b58744fc9ee40a5005bbff9a590d8e1f7dbe82baf33ef07d5",
              "Inkling-2-Mini-Vision-v2.sumoserve")
# the word list: the .sumoserve manifest does not carry it, and preparing fails without it. Kept under its own name in
# the download folder, so another family's tokenizer.json never replaces it. SHA-256 = the LFS oid at INK_REV.
INK_TOKENIZER = ("tokenizer.json", 26178678, "7f332727f9a3f093dd452a39cc978e6757627e5dad1b0673aa4e75174f236dd6",
                 "Inkling-2-Mini-tokenizer.json")
INK_BUILDS = {
    "SQ-10": {"title": "SQ-10", "bpw": None, "files": {
        "shard1": ("Inkling-2-Mini-SQ-10.strata", 10471526400, "ac4d452ad03e4930abd9d46f9c5eec22b2f75a1da45a1e49bd24ccd58b065934",
                   "Inkling-2-Mini-SQ-10.sumoserve"),
        "mmproj": INK_VISION, "tokenizer": INK_TOKENIZER}},
}


def _family():
    """The engine's Qwen4 rules: the installed server folder, or the source tree's terminal/ (tests, dev)."""
    for d in (paths.SERVER_DIR, Path(__file__).resolve().parents[3] / "terminal"):
        if (d / "sumoserve_control" / "qwen4_family.py").is_file():
            if str(d) not in sys.path:
                sys.path.insert(0, str(d))
            break
    from sumoserve_control import qwen4_family
    return qwen4_family


def _row(entry: dict, family: str) -> dict:
    """What every family's rows share: the family row's words, uncensored or not."""
    f = FAMILIES[family]
    return {"family": family, "family_title": f["title"], "maker": f["maker"], "size": f["size"],
            "good_at": f["good_at"], "engine": f["engine"], "uncensored": bool(entry.get("uncensored")),
            "memory_gb": entry.get("memory_gb")}


def _resolve_fn(entry: dict, card_gib: float) -> dict:
    build = FN_BUILDS[entry["build"]]
    out = []
    for role, (remote, size, sha) in build["files"].items():
        out.append({"role": role, "name": Path(remote).name, "remote": remote, "bytes": size, "sha256": sha,
                    "repo": FN_REPO, "revision": FN_REV})
    f = FAMILIES["qwen3.8-flash-next"]
    return {
        "id": entry["id"], "title": f["title"], "quant": entry["build"], "group": entry["group"],
        "build_title": build["title"], "summary": entry["summary"], "description": f"{f['about']} {entry['summary']}",
        "license": f["license"], "repo": FN_REPO, "revision": FN_REV, "files": out, "prepared_gb": build["pack_gb"],
        "fits_card_gib": card_gib, "bits_per_weight": build["bpw"], "card_gib": card_gib,
        "tested": entry.get("tested"), "known_issues": list(entry.get("known_issues") or []),
        **_row(entry, "qwen3.8-flash-next"),
    }


def _resolve_ink(entry: dict, card_gib: float) -> dict:
    build = INK_BUILDS[entry["build"]]
    out = [{"role": role, "name": local[0] if local else Path(remote).name, "remote": remote, "bytes": size,
            "sha256": sha, "repo": INK_REPO, "revision": INK_REV}
           for role, (remote, size, sha, *local) in build["files"].items()]
    f = FAMILIES["inkling-2-mini"]
    return {
        "id": entry["id"], "title": f["title"], "quant": entry["build"], "group": entry["group"],
        "build_title": build["title"], "summary": entry["summary"], "description": f"{f['about']} {entry['summary']}",
        "license": f["license"], "repo": INK_REPO, "revision": INK_REV, "page": "thinkingmachines/Inkling-2-Mini",
        "files": out, "prepared_gb": 0.1,
        "fits_card_gib": card_gib, "bits_per_weight": build["bpw"], "card_gib": card_gib,
        "tested": entry.get("tested"), "known_issues": list(entry.get("known_issues") or []),
        **_row(entry, "inkling-2-mini"),
    }


def _resolve(entry: dict, q, card_gib: float) -> dict:
    if entry.get("family", "qwen4") == "qwen3.8-flash-next":
        return _resolve_fn(entry, card_gib)
    if entry.get("family") == "inkling-2-mini":
        return _resolve_ink(entry, card_gib)
    build = entry["build"]
    row = q.GGUF_QUANTS[build]
    files, remote = q.gguf_files(build), q.gguf_remote(build)
    out = []
    for role in ROLES:
        name, size, sha = files[role][:3]
        repo, rev = q.gguf_source(build, role)
        out.append({"role": role, "name": name, "remote": remote[role], "bytes": size, "sha256": sha,
                    "repo": repo, "revision": rev})
    repo, rev = q.gguf_source(build, "shard1")
    return {
        "id": entry["id"], "title": FAMILY["title"], "quant": build, "group": entry["group"],
        "build_title": row.get("title", build), "summary": entry["summary"],
        "description": f"{FAMILY['about']} {entry['summary']}",
        "license": FAMILY["license"], "repo": repo, "revision": rev, "files": out,
        "prepared_gb": round((row["trunk_view"] + row["pack"]) / 1e9 + 0.2, 1),
        "fits_card_gib": row.get("vram_min_gib"), "bits_per_weight": row.get("bpw"), "card_gib": card_gib,
        "tested": entry.get("tested"), "known_issues": list(entry.get("known_issues") or []),
        **_row(entry, "qwen4"),
    }


def load_catalog() -> dict:
    data = json.loads(CATALOG_FILE.read_text(encoding="utf-8"))
    q = _family()
    return {e["id"]: _resolve(e, q, e.get("card_gib", data["card_gib"])) for e in data["models"]}


CATALOG = load_catalog()
DEFAULT = "qwen4-35b-a3b"
QWEN4 = CATALOG[DEFAULT]


NEW_CARDS_ONLY = {"qwen3.8-flash-next"}      # its engine is only in engine\\ (RTX 20 and newer), not engine-cuda12\\


def offered(model_id: str, current: str | None = None, hw: dict | None = None) -> bool:
    """Listed to pick or download only once it ran on SumoServe: catalog "tested", and only
    where this PC's card has an engine for it (hw = the setup's hardware): a family whose engine the card
    lacks is refused at start, after its download. The model a PC already runs stays usable."""
    m = CATALOG.get(model_id)
    if not m or not (m["tested"] or model_id == current):
        return False
    return not (hw and m["family"] in NEW_CARDS_ONLY and hardware.engine_for(hw) == "cuda12")


def download_gb(model: dict) -> float:
    return round(sum(f["bytes"] for f in model["files"]) / 1e9, 1)


def url(model: dict, f: dict) -> str:
    return f"{HF_HOST}/{f.get('repo') or model['repo']}/resolve/{f.get('revision') or model['revision']}/{f['remote']}"


def hf_page(model: dict) -> str:
    """The page a list links to: the maker's own ("page") where the pack comes from somewhere else."""
    return f"{HF_HOST}/{model.get('page') or model['repo']}"


def pack_dir(model: dict, prep: Path) -> Path:
    """The experts' index and tokenizer: Qwen4's prep\\pack; Flash-Next's prep\\pack-<build>, the engine's own name, so a
    pack prepared before is used as it is. Inkling-2-Mini: only its tokenizer."""
    return prep / ("pack" if model["family"] == "qwen4" else f"pack-{model['quant']}")


def is_prepared(model: dict, prep: Path) -> bool:
    pack = pack_dir(model, prep)
    if model["family"] == "inkling-2-mini":
        return (pack / "tokenizer" / "vocab.json").is_file()
    ok = (pack / "native_experts.txt").is_file() and (pack / "tokenizer" / "vocab.json").is_file()
    return ok and (model["family"] != "qwen4" or (prep / "trunk40.gguf").is_file())


def prep_dir_for(model_id: str, base: Path) -> Path:
    """Each model's prepared files in their own folder; the default keeps the folder it always had."""
    return base if model_id == DEFAULT else base / model_id
