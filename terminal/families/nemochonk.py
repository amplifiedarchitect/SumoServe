# Copyright Efficiency Solutions LLC. Licensed under the PolyForm Shield License 1.0.0 (see LICENSE.md).
"""NemoChonk-Nano-95B-A7B: its engine authors' packs (sumoserve_control/nemochonk_family.py: sizes, SHA-256, the pinned commit).
Its own engine program reads the pack and the picture reader."""
from pathlib import Path

from sumoserve_control import nemochonk_family as ncf

from .common import one_file_ready, pinned, set_flag, tokenizer_there, write_tokenizer

ID = "nemochonk"
INFO = {"title": "NemoChonk-Nano-95B-A7B", "maker": "Mistral AI", "size": "95B, 7B active", "good_at": "strong answers, tools, pictures",
        "license": "Mistral 5 Ecosystem Open-Weight License (model page)", "engine": "sumoserve-engine-nemochonk.exe",
        "about": "Mistral AI's Mistral 5 Nano (NemoChonk-Nano-95B-A7B), a mixture-of-experts model (7B active per token): "
                 "chat, code, tools and pictures."}
REPO, REVISION = "strata-engine/NemoChonk-Nano-95B-A7B-Preview-Strata", "d3b310494081437ae27c6617e733d733ce43a098"
VISION = ("NemoChonk-Nano-95B-A7B-Vision.strata", 1742110720, "61441ddcea8bba6e78495407f3e85ce6b2d04b9c15a16012b664d32c4b7259bf",
          "NemoChonk-Nano-95B-A7B-Vision.sumoserve")
TOKENIZER = ("tokenizer/tokenizer.json", 22176222, "d1a79d6979bfe8037c6ef5cb42812ce9e0740261cdcdcd3e42e6e0d7d81547e3",
             "NemoChonk-Nano-95B-A7B-tokenizer.json")
TEMPLATE = ("tokenizer/chat_template.jinja", 3117, "e4e23e1b23855c04f60e1b70371cf91e6d1f925e7e720b816a5df4ec5bcbf093",
            "NemoChonk-Nano-95B-A7B-chat_template.jinja")
BUILDS = {
    "Ultra": {"title": "Ultra (MXFP4 experts)", "bpw": 4.25, "files": {
        "shard1": ("NemoChonk-Nano-95B-A7B-Ultra.strata", 50699124736,
                   "ee07f145f15acf958082bae3028c328d13b88d1acc2140597dc1cffc2c84eb1c", "NemoChonk-Nano-95B-A7B-Ultra.sumoserve"),
        "mmproj": VISION, "tokenizer": TOKENIZER, "template": TEMPLATE}},
}


def build(name: str) -> dict:
    b = BUILDS[name]
    return {"build_title": b["title"], "repo": REPO, "revision": REVISION, "page": "mistralai/NemoChonk-Nano-95B-A7B-Preview",
            "files": pinned(b["files"], REPO, REVISION), "prepared_gb": 0.1, "bits_per_weight": b["bpw"]}


def pack_dir(quant: str, prep: Path) -> Path:
    return prep / f"pack-{quant}"


def prepared(quant: str, prep: Path) -> bool:
    return tokenizer_there(pack_dir(quant, prep))


def prepare(run, quant: str, files: dict, prep: Path) -> dict:
    """The tokenizer, from the downloaded tokenizer.json and chat template."""
    pack = pack_dir(quant, prep)
    return write_tokenizer(run, pack, "import nemochonk_tokenizer as t; t.convert_files(sys.argv[1], sys.argv[2], sys.argv[3])",
                           [files["tokenizer"], files["template"], pack / "tokenizer"])


ready = one_file_ready


def launch(c) -> dict:
    """The engine's own plan for this PC: where the experts go, the picture reader beside the pack, no drafter (its DMTP5
    file is not downloaded)."""
    pictures = c.files.get("mmproj") if c.vals["vision"] else None
    plan = ncf.build_run_config(c.files["shard1"], INFO["engine"], [g for g in c.hw.get("gpus") or [] if g],
                                float((c.hw.get("ram") or {}).get("total_gib") or 64.0), ctx=min(c.ctx, ncf.MAX_CONTEXT), mtp=False,
                                mmproj=pictures)
    args, config = plan["args"], {"arch": "nemochonk"}
    if not pictures:
        args = set_flag(set_flag(args, "--vision"), "--vision-mode")
    else:
        # serve makes --vision / --vision-mode from these keys at every start (serve/nemochonk_kind._pack_keys)
        dev = args[args.index("--vision-mode") + 1] if "--vision-mode" in args[:-1] else "cpu"
        config.update({ncf.VISION_CONFIG_KEY: pictures, ncf.VISION_DEVICE_KEY: dev,
                       ncf.VISION_RAM_KEY: round(ncf.gib_of(ncf.VISION_FILE) or 0.0, 2) if dev == "cpu" else 0.0})
    return {"args": args, "tokenizer": c.prep["tokenizer"], "model_name": "nemochonk-nano-95b-a7b", "config": config, "vision_model": None}
