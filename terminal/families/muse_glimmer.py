# Copyright Efficiency Solutions LLC. Licensed under the PolyForm Shield License 1.0.0 (see LICENSE.md).
"""Muse Glimmer 1.5 30B: a dense model, all of it on the graphics card where it fits, else shared with the processor.
Sizes, SHA-256 and the pinned commit: sumoserve_control/glimmer_family.py. Its own engine program reads the GGUF, its
draft model and its picture reader."""
from pathlib import Path

from sumoserve_control import glimmer_family as gf, glimmer_fit

from .common import one_file_ready, pinned, tokenizer_there, write_tokenizer

ID = "muse_glimmer"
INFO = {"title": "Muse Glimmer 1.5 30B", "maker": "Meta", "size": "30B", "good_at": "chat, code, tools, pictures",
        "license": "Apache-2.0, with Meta's Muse Glimmer usage policy (model page)", "engine": "sumoserve-engine-glimmer.exe",
        "about": "Meta's Muse Glimmer 1.5 with 30B parameters, all active for every token: chat, code, tools and pictures."}
BUILDS = {"GSQ-RCO-IQ3_S": {"title": "GSQ-RCO-IQ3_S (ISTA-DASLab GGUF)", "bpw": 3.24},
          "GSQ-RCO-IQ2_XS": {"title": "GSQ-RCO-IQ2_XS (ISTA-DASLab GGUF)", "bpw": 2.65}}       # 8 to 12 GB cards
FILES = {"draft": gf.DFLASH_FILE, "mmproj": gf.MMPROJ_FILE}


def build(name: str) -> dict:
    b, names = BUILDS[name], {"shard1": gf.GSQ_FILENAMES[name], **FILES}
    return {"build_title": b["title"], "repo": gf.GSQ_REPO, "revision": gf.GSQ_REVISION, "page": gf.ORIGINAL_REPO,
            "files": pinned({role: (f, *gf.GSQ_FILES[f]) for role, f in names.items()}, gf.GSQ_REPO, gf.GSQ_REVISION),
            "prepared_gb": 0.1, "bits_per_weight": b["bpw"]}


def pack_dir(quant: str, prep: Path) -> Path:
    return prep / f"pack-{quant}"


def prepared(quant: str, prep: Path) -> bool:
    return tokenizer_there(pack_dir(quant, prep))


def prepare(run, quant: str, files: dict, prep: Path) -> dict:
    """The tokenizer and the chat template, from the model file itself."""
    pack = pack_dir(quant, prep)
    return write_tokenizer(run, pack, "import sumoserve_tokenizer as t; t.extract(sys.argv[1], sys.argv[2])", [files["shard1"], pack])


ready = one_file_ready


def launch(c) -> dict:
    """The authors' plan for this PC (glimmer_fit): the draft model and the picture reader's place follow the card's
    memory; the engine picks its context format by itself."""
    cards = [g for g in c.hw.get("gpus") or [] if g]
    quant = next((b for b, f in gf.GSQ_FILENAMES.items() if f == Path(c.files["shard1"]).name), None)
    card = max(cards, key=lambda g: g.get("vram_gib") or 0, default={})
    args = glimmer_fit.launch_plan(c.files["shard1"], float(card.get("vram_gib") or 24.0),
                                   float((c.hw.get("ram") or {}).get("total_gib") or 64.0), build=quant, context=c.ctx,
                                   sm_major=int((card.get("cc") or [8])[0]), draft_path=c.files.get("draft"),
                                   mmproj_path=c.files.get("mmproj"))
    if not c.vals["vision"] and "--mmproj" in args:
        at = args.index("--mmproj")
        del args[at:at + 4]                       # --mmproj FILE --vision-mode MODE
    return {"args": args, "tokenizer": c.prep["tokenizer"], "model_name": "muse-glimmer-1.5-30b", "config": {"arch": gf.ARCH},
            "vision_model": None}
