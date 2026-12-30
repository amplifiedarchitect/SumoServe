# Copyright Efficiency Solutions LLC. Licensed under the PolyForm Shield License 1.0.0 (see LICENSE.md).
"""Qwen3.8-Flash-Next. Pins: the engine's own (data/gguf_fingerprints.json, sumoserve_control/pictures.py)."""
from pathlib import Path

from sumoserve_control import mac_fit

from .common import BACKEND, engine_flags, picture_reader, pinned, tokenizer_there, two_files_ready

ID = "qwen3.8-flash-next"
INFO = {"title": "Qwen3.8-Flash-Next", "maker": "Alibaba (Qwen)", "size": "125B, 6B active", "good_at": "strongest answers, long reading",
        "license": "Apache 2.0", "engine": "sumoserve-engine-fn.exe",
        "about": "Alibaba's Qwen3.8-Flash-Next 125B mixture-of-experts model (6B active per token): chat, code, tools and pictures."}
REPO, REVISION = "ISTA-DASLab/Qwen3.8-Flash-Next-GSQ-RCO-GGUF", "ed59f92082b1e93c0e96d60a8b11aab089b52f09"
MMPROJ = ("mmproj-Qwen3.8-Flash-Next-BF16.gguf", 907543008, "b1a82259702816a5330d7bd7607cd9676b11780e79ff7348c21103ff3ce49bd0")
BUILDS = {
    "Q2_0": {"title": "GSQ-RCO Q2_0", "bpw": 3.003, "pack_gb": 1.5, "files": {
        "shard1": ("Q2_0/Qwen3.8-Flash-Next-GSQ-RCO-Q2_0-00001-of-00002.gguf", 37623740192,
                   "69820c02ec7d0b45ef2ebb19d6620299db749fe2aded7f39f93c6b88b199b720"),
        "shard2": ("Q2_0/Qwen3.8-Flash-Next-GSQ-RCO-Q2_0-00002-of-00002.gguf", 28800138432,
                   "316b46f3a2dbd68c900f43136ab9449f9dcc3725dfd8c794847c204bc161e113"),
        "mmproj": MMPROJ}},
}


def build(name: str) -> dict:
    b = BUILDS[name]
    return {"build_title": b["title"], "repo": REPO, "revision": REVISION, "files": pinned(b["files"], REPO, REVISION),
            "prepared_gb": b["pack_gb"], "bits_per_weight": b["bpw"]}


def pack_dir(quant: str, prep: Path) -> Path:
    return prep / f"pack-{quant}"                 # the engine's own name: a pack prepared before is used as it is


def prepared(quant: str, prep: Path) -> bool:
    pack = pack_dir(quant, prep)
    return (pack / "native_experts.txt").is_file() and tokenizer_there(pack)


def prepare(run, quant: str, files: dict, prep: Path) -> dict:
    """The experts' index and the tokenizer; the engine reads the experts from the shards where they are."""
    pack = pack_dir(quant, prep)
    if not prepared(quant, prep):
        prep.mkdir(parents=True, exist_ok=True)
        run.step("The experts' index and the tokenizer", 10)
        run.tool(["tools/iq_pack.py", "--gguf", files["shard1"], "--out", pack], "the experts' index")
    return {"pack": str(pack)}


def ready(prep: dict, files: dict) -> bool:
    return two_files_ready(prep.get("pack"), files)


def spec_args(c) -> list:
    if BACKEND == "cuda":
        return ["--spec", "4", "--spec-min-p", "0.5"]
    # the engine's own start on a Mac (mac_fit.engine_args): it does not serve without --prefill
    streams = mac_fit.streams(c.prep.get("quant") or "Q2_0", (c.hw.get("ram") or {}).get("total_gib") or 0)
    return ["--spec", "2", "--expert-cache", "64", "--mmap-experts", "--prefill", "auto", *(["--suffix-draft", "0"] if streams else [])]


def launch(c) -> dict:
    args = ["--pack", c.prep["pack"], "--native", c.files["shard1"], "--ple-gguf", c.files["shard2"],
            "--expert-profile", str(c.server / "data" / "expert-profile.bin"),
            *spec_args(c), "--max-context", str(c.ctx)]
    return {"args": engine_flags(args, c), "tokenizer": str(Path(c.prep["pack"]) / "tokenizer"), "model_name": "qwen3.8-flash-next",
            "config": {}, "vision_model": c.files["shard1"] if picture_reader(c) else None}
