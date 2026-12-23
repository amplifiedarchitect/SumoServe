# Copyright Efficiency Solutions LLC. Licensed under the PolyForm Shield License 1.0.0 (see LICENSE.md).
"""Inkling-2-Mini: its publisher's packs (sumoserve_control/inkling_family.py: sizes, SHA-256, the pinned commit). Its own
engine program reads the model and its picture reader."""
from pathlib import Path

from .common import one_file_ready, pinned, tokenizer_there, write_tokenizer

ID = "inkling-2-mini"
INFO = {"title": "Inkling-2-Mini", "maker": "Thinking Machines", "size": "looped mixture of experts", "good_at": "small and quick, pictures",
        "license": "Thinking Machines' license (model page)", "engine": "sumoserve-engine-inkling.exe",
        "about": "Thinking Machines' Inkling-2-Mini, a looped mixture-of-experts model: chat, code, tools and pictures."}
REPO, REVISION = "strata-engine/Inkling-2-Mini-Strata", "5623ceb47d7a01db827460ce1c23e7818a75661b"
VISION = ("Inkling-2-Mini-Vision-v2.strata", 636551168, "34a176505276729b58744fc9ee40a5005bbff9a590d8e1f7dbe82baf33ef07d5",
          "Inkling-2-Mini-Vision-v2.sumoserve")
# the word list, which the model file does not carry; under its own name, so another family's tokenizer.json never replaces it
TOKENIZER = ("tokenizer.json", 26178678, "7f332727f9a3f093dd452a39cc978e6757627e5dad1b0673aa4e75174f236dd6", "Inkling-2-Mini-tokenizer.json")
BUILDS = {
    "SQ-10": {"title": "SQ-10", "bpw": None, "files": {
        "shard1": ("Inkling-2-Mini-SQ-10.strata", 10471526400, "ac4d452ad03e4930abd9d46f9c5eec22b2f75a1da45a1e49bd24ccd58b065934",
                   "Inkling-2-Mini-SQ-10.sumoserve"),
        "mmproj": VISION, "tokenizer": TOKENIZER}},
}


def build(name: str) -> dict:
    b = BUILDS[name]
    return {"build_title": b["title"], "repo": REPO, "revision": REVISION, "page": "thinkingmachines/Inkling-2-Mini",
            "files": pinned(b["files"], REPO, REVISION), "prepared_gb": 0.1, "bits_per_weight": b["bpw"]}


def pack_dir(quant: str, prep: Path) -> Path:
    return prep / f"pack-{quant}"


def prepared(quant: str, prep: Path) -> bool:
    return tokenizer_there(pack_dir(quant, prep))


def prepare(run, quant: str, files: dict, prep: Path) -> dict:
    """The tokenizer, from the model file's own manifest (its chat template) and the word list."""
    pack = pack_dir(quant, prep)
    return write_tokenizer(run, pack, "import inkling_tokenizer as t; "
                           "t.convert_manifest(t.read_manifest(sys.argv[1]), sys.argv[2], tokenizer_json_path=sys.argv[3])",
                           [files["shard1"], pack / "tokenizer", files["tokenizer"]])


ready = one_file_ready


def launch(c) -> dict:
    """The engine's own arguments (setup.py install_inkling2, adopt.plan): the nearest of its KV formats, no drafter (its
    DFlash 2 file is not downloaded)."""
    args = ["--native", c.files["shard1"], "--max-context", str(c.ctx), "--kv", "k8v8" if c.kv == "int8" else "k8v4"]
    if c.vals["vision"] and c.files.get("mmproj"):
        args += ["--vision", c.files["mmproj"]]
    return {"args": [*args, "--draft", "off"], "tokenizer": c.prep["tokenizer"], "model_name": "inkling-2-mini",
            "config": {"arch": "inkling2_loop"}, "vision_model": None}
