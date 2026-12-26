# Copyright Efficiency Solutions LLC. Licensed under the PolyForm Shield License 1.0.0 (see LICENSE.md).
"""Qwen4-35B-A3B. Files, sizes and SHA-256 come from the engine's own pins (sumoserve_control/qwen4_family.py)."""
import os
import shutil
from pathlib import Path

from sumoserve_control import qwen4_family as q

from .common import BACKEND, engine_flags, picture_reader, tokenizer_there, two_files_ready

ID = "qwen4"
INFO = {"title": "Qwen4-35B-A3B", "maker": "Alibaba (Qwen)", "size": "35B, 3B active", "good_at": "fast chat, code, pictures",
        "license": "Apache 2.0", "engine": "sumoserve-engine.exe",
        "about": "Alibaba's Qwen4 35B mixture-of-experts model (3B active per token): chat, code, tools and pictures."}
DRAFT_LAYER = "mtp-rt-blk40"                     # its folder beside the prepared model
ROLES = ("shard1", "shard2", "mmproj")            # what SumoServe reads (the draft layer is cut from shard 1)


def build(name: str) -> dict:
    row, files, remote = q.GGUF_QUANTS[name], q.gguf_files(name), q.gguf_remote(name)
    out = []
    for role in ROLES:
        local, size, sha = files[role][:3]
        repo, rev = q.gguf_source(name, role)
        out.append({"role": role, "name": local, "remote": remote[role], "bytes": size, "sha256": sha, "repo": repo, "revision": rev})
    repo, rev = q.gguf_source(name, "shard1")
    return {"build_title": row.get("title", name), "repo": repo, "revision": rev, "files": out,
            "prepared_gb": round((row["trunk_view"] + row["pack"]) / 1e9 + 0.2, 1), "bits_per_weight": row.get("bpw"),
            "fits_card_gib": row.get("vram_min_gib")}


def pack_dir(quant: str, prep: Path) -> Path:
    return prep / "pack"


def _indexed(pack: Path) -> bool:
    return (pack / "native_experts.txt").is_file() and tokenizer_there(pack)


def prepared(quant: str, prep: Path) -> bool:
    return _indexed(prep / "pack") and (prep / "trunk40.gguf").is_file()


def prepare(run, quant: str, files: dict, prep: Path) -> dict:
    prep.mkdir(parents=True, exist_ok=True)
    trunk, pack, mtp, profile = prep / "trunk40.gguf", prep / "pack", prep / DRAFT_LAYER, prep / "expert-profile-40x256.bin"
    if not trunk.is_file():
        run.step("The model's main layers (about 20 GB, a few minutes)", 5)
        tmp = trunk.with_name(trunk.name + ".part")
        run.tool(["tools/qwen4_split_gguf.py", "--gguf", files["shard1"], "--out", tmp, *q.gguf_split_args(quant)], "the main layers")
        os.replace(tmp, trunk)
    if not _indexed(pack):
        run.step("The experts' index and the tokenizer", 55)
        run.tool(["tools/iq_pack.py", "--gguf", trunk, "--out", pack, "--compat-bf16"], "the experts' index")
    mtp_ok = (mtp / "dense.bin").is_file()
    if not mtp_ok:
        run.step("The draft layer, from the model's own file", 80)
        try:
            run.tool(["tools/qwen4_mtp_rt.py", "--gguf", files["shard1"], "--out", mtp, "--experts", "native"], "the draft layer")
            shutil.copyfile(run.server / "data" / "draft_vocab.bin", mtp / "draft_vocab.bin")
            mtp_ok = True
        except (RuntimeError, OSError):
            shutil.rmtree(mtp, ignore_errors=True)      # the model runs without it (slower writing)
    if not profile.is_file():
        q.write_uniform_profile(profile, 40, 256, backend=BACKEND)
    return {"trunk": str(trunk), "pack": str(pack), "profile": str(profile), "mtp": str(mtp) if mtp_ok else ""}


def ready(prep: dict, files: dict) -> bool:
    return two_files_ready(prep.get("trunk"), files)


def launch(c) -> dict:
    prep, cards = c.prep, c.hw.get("gpus") or [{}]
    args = q.gguf_engine_args(prep["trunk"], c.files["shard2"], pack=prep["pack"], profile=prep["profile"], vision=picture_reader(c),
                              ctx=c.ctx, kv=c.kv, vram_gb=max((g.get("vram_gib") or 0) for g in cards) or None,
                              ram_gb=(c.hw.get("ram") or {}).get("total_gib"),
                              unified=BACKEND == "metal", backend=BACKEND)
    # the build in its own words: the server's rules for the draft layer, pictures and memory differ per build
    config = {"arch": q.ARCH, q.BUILD_CONFIG_KEY: prep["quant"]}
    if c.vals["mtp"]:
        # a layer that was never made is named too: the server then starts without it and says so
        # auto: a card with no room for the layer starts without it (server.nodraft_retry_args)
        config.update({q.MTP_CONFIG_KEY: prep.get("mtp") or str(Path(prep["trunk"]).with_name(DRAFT_LAYER)),
                       q.MTP_MODE_KEY: "auto", q.MTP_SPEC_CONFIG_KEY: int(c.vals["mtp_spec"])})
    # every build keeps the one name, so a saved provider in Sumo keeps its model id
    return {"args": engine_flags(args, c), "tokenizer": str(Path(prep["pack"]) / "tokenizer"), "model_name": "qwen4-35b-a3b",
            "config": config, "vision_model": prep["trunk"] if picture_reader(c) else None}
