# Copyright Efficiency Solutions LLC. Licensed under the PolyForm Shield License 1.0.0 (see LICENSE.md).
"""Qwen4-35B-A3B. Files, sizes and SHA-256 come from the engine's own pins (sumoserve_control/qwen4_family.py)."""
import os
import shutil
from pathlib import Path

from sumoserve_control import qwen4_family as q

from .common import BACKEND, backend, engine_flags, picture_reader, tokenizer_there, two_files_ready

ID = "qwen4"
INFO = {"title": "Qwen4-35B-A3B", "maker": "Alibaba (Qwen)", "size": "35B, 3B active", "good_at": "fast chat, code, pictures",
        "license": "Apache 2.0", "engine": "sumoserve-engine.exe",
        "about": "Alibaba's Qwen4 35B mixture-of-experts model (3B active per token): chat, code, tools and pictures."}
DRAFT_LAYER = "mtp-rt-blk40"                     # its folder beside the prepared model
ROLES = ("shard1", "shard2", "mmproj")            # what SumoServe reads (the draft layer is cut from shard 1)

# The build with calibrated 4-bit float experts, for RTX 50 cards: the experts of RadixArk's checkpoint, everything else from BASE's own files.
# Listed as Beta, on those cards only, until it has run on one (catalog.json).
NVFP4, BASE = "NVFP4", "UD-IQ4_XS"
NVFP4_REPO, NVFP4_REVISION = "RadixArk/Qwen4-35B-A3B-NVFP4", "b5e5f103d0413640b83981af5b9cb932fd0e6d53"
NVFP4_FILES = (
    ("model.safetensors.index.json", 13708825, "d9a3a102b669ec1be69fb9fd532e4f8dab63a6505240c677ae3a276ab215294c"),
    ("model-00006-of-00011.safetensors", 5001858732, "ffb28872f4e6b7ded5d607543b3efe7a2e4227997cd6688b8d3a22da18c4899f"),
    ("model-00007-of-00011.safetensors", 5003655704, "a9c6ee89bdf9226257a667c6dde66d8a9ae981f1ae8282a8c8937439642b5bd3"),
    ("model-00008-of-00011.safetensors", 4985053736, "44312db528b88f06f84f33a2b18a5c8635ecbfa9d56fbfb10ab4474d2564239d"),
    ("model-00009-of-00011.safetensors", 5003360472, "268bd47f06b70c160ecd70a151e2ed5cc18c30af3c3b3f939b7841445fc8a307"),
    ("model-00010-of-00011.safetensors", 4783456968, "090252248c2837f16c172572f091256ec74f6af20f6911c111b66f9273f3168e"),
)


# Unsloth's files from before Dynamic v3.5: a PC that has them keeps using them, beside the newer build of the same name (catalog.json).
BEFORE = {f"{name}-{pin[0][:8]}": name for name, pin in q.GGUF_SHARD1_BEFORE.items()}


# Community builds made from one of Unsloth's, with the same formats and size: only the first file is their own.
VARIANTS = {
    "UD-Q2_K_XL-abliterated": {
        "of": "UD-Q2_K_XL", "title": "UD-Q2_K_XL uncensored (SC117, Mac)",
        "repo": "SC117/Qwen4-35B-A3B-abliterated-UD-GGUF", "revision": "bcecd41730a26cb047d276ed1597d60eeeff0214",
        "remote": "UD-Q2_K_XL/Qwen4-35B-A3B-abliterated-UD-Q2_K_XL-00001-of-00002.gguf",
        "bytes": 16_161_538_144, "sha256": "e06c3110cdf164b0e6cb7149174133a2f79c99bec81fd9b334fa2bfe3d1e2951"},
}


def _base(name: str) -> str:
    return BASE if name == NVFP4 else VARIANTS[name]["of"] if name in VARIANTS else BEFORE.get(name, name)


def _build_nvfp4() -> dict:
    base = build(BASE)
    files = base["files"] + [{"role": f"experts{i}", "name": name, "remote": name, "bytes": size, "sha256": sha, "repo": NVFP4_REPO, "revision": NVFP4_REVISION}
                             for i, (name, size, sha) in enumerate(NVFP4_FILES)]
    return {**base, "build_title": "NVFP4 (RadixArk, RTX 50)", "page": NVFP4_REPO, "files": files, "prepared_gb": 22.7, "bits_per_weight": 4.51, "fits_card_gib": 24.0}


def build(name: str) -> dict:
    if name == NVFP4:
        return _build_nvfp4()
    kind = _base(name)
    row, files, remote = q.GGUF_QUANTS[kind], q.gguf_files(kind), q.gguf_remote(kind)
    out = []
    for role in ROLES:
        local, size, sha = files[role][:3]
        repo, rev = q.gguf_source(kind, role)
        if role == "shard1" and name in BEFORE:
            rev, size, sha = q.GGUF_SHARD1_BEFORE[kind]
        elif role == "shard1" and kind in q.GGUF_SHARD1_BEFORE:       # its own name: the download never replaces the file from before
            local = local.replace("-00001-of-", "-v3.5-00001-of-")
        out.append({"role": role, "name": local, "remote": remote[role], "bytes": size, "sha256": sha, "repo": repo, "revision": rev})
    own = VARIANTS.get(name)
    if own:
        out[0].update({k: own[k] for k in ("remote", "bytes", "sha256", "repo", "revision")}, name=own["remote"].rsplit("/", 1)[-1])
    repo, rev = out[0]["repo"], out[0]["revision"]
    title = own["title"] if own else row.get("title", kind)
    return {"build_title": title.replace(")", ", earlier version)") if name in BEFORE else title, "repo": repo, "revision": rev, "files": out,
            "prepared_gb": round((row["trunk_view"] + row["pack"]) / 1e9 + 0.2, 1), "bits_per_weight": row.get("bpw"),
            "fits_card_gib": row.get("vram_min_gib"), "backends": list(q.kq_backends(kind))}


def pack_dir(quant: str, prep: Path) -> Path:
    return prep / "pack"


def _indexed(pack: Path) -> bool:
    return (pack / "native_experts.txt").is_file() and tokenizer_there(pack)


def prepared(quant: str, prep: Path) -> bool:
    if quant == NVFP4 and not (prep / "pack" / "experts.bin").is_file():
        return False
    return _indexed(prep / "pack") and (prep / "trunk40.gguf").is_file()


def prepare(run, quant: str, files: dict, prep: Path) -> dict:
    prep.mkdir(parents=True, exist_ok=True)
    trunk, pack, mtp, profile = prep / "trunk40.gguf", prep / "pack", prep / DRAFT_LAYER, prep / "expert-profile-40x256.bin"
    if not trunk.is_file():
        run.step("The model's main layers" + ("" if quant == NVFP4 else " (about 20 GB, a few minutes)"), 5)
        tmp = trunk.with_name(trunk.name + ".part")
        run.tool(["tools/qwen4_split_gguf.py", "--gguf", files["shard1"], "--out", tmp, *q.gguf_split_args(_base(quant)),
                  *(["--without-experts"] if quant == NVFP4 else [])], "the main layers")
        os.replace(tmp, trunk)
    if quant == NVFP4 and not (_indexed(pack) and (pack / "experts.bin").is_file()):
        run.step("The experts in RTX 50's own format (about 21 GB, a few minutes)", 20)
        tmp = pack.with_name("pack.part")
        shutil.rmtree(tmp, ignore_errors=True)
        source = list(dict.fromkeys(Path(p).parent for role, p in files.items() if role.startswith("experts")))
        run.tool(["tools/qwen4_nvfp4_pack.py", "--dense-gguf", trunk, "--out", tmp, "--model", *source], "the experts")
        run.tool(["tools/qwen4_nvfp4_pack.py", "--check", "--out", tmp, "--model", *source], "the experts' check")
        shutil.rmtree(pack, ignore_errors=True)
        os.replace(tmp, pack)
    if quant != NVFP4 and not _indexed(pack):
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
        q.write_uniform_profile(profile, 40, 256, backend=backend(getattr(run, "hw", {})))
    return {"trunk": str(trunk), "pack": str(pack), "profile": str(profile), "mtp": str(mtp) if mtp_ok else ""}


def ready(prep: dict, files: dict) -> bool:
    return two_files_ready(prep.get("trunk"), files)


def on_the_card(quant: str, cards: list) -> bool:
    """The card holds the build with 4 GB to spare: next to all its experts are there. On a smaller card this RAM mode locks more RAM than Windows gives."""
    size = max((g.get("vram_gib") or 0 for g in cards), default=0)
    return BACKEND == "cuda" and quant != NVFP4 and size + 0.1 >= (q.GGUF_QUANTS[_base(quant)].get("vram_min_gib") or 999) + 4


def launch(c) -> dict:
    prep, cards = c.prep, c.hw.get("gpus") or [{}]
    args = q.gguf_engine_args(prep["trunk"], c.files["shard2"], pack=prep["pack"], profile=prep["profile"], vision=picture_reader(c),
                              ctx=c.ctx, kv=c.kv, vram_gb=max((g.get("vram_gib") or 0) for g in cards) or None,
                              ram_gb=(c.hw.get("ram") or {}).get("total_gib"),
                              unified=BACKEND == "metal", backend=backend(c.hw))
    if backend(c.hw) == "cuda" and on_the_card(prep["quant"], cards):
        args.append("--resident-experts")                      # RAM holds only the experts the card does not
    # the build in its own words: the server's rules for the draft layer, pictures and memory differ per build
    config = {"arch": q.ARCH, q.BUILD_CONFIG_KEY: _base(prep["quant"])}
    if c.vals.get("drafting", "mtp") != "off":
        # with DFlash 2 too: the layer drafts when DFlash 2 cannot (drafting.decide)
        # a layer that was never made is named too: the server then starts without it and says so
        # auto: a card with no room for the layer starts without it (server.nodraft_retry_args)
        config.update({q.MTP_CONFIG_KEY: prep.get("mtp") or str(Path(prep["trunk"]).with_name(DRAFT_LAYER)),
                       q.MTP_MODE_KEY: "auto", q.MTP_SPEC_CONFIG_KEY: int(c.vals["mtp_spec"])})
    # every build keeps the one name, so a saved provider in Sumo keeps its model id
    return {"args": engine_flags(args, c), "tokenizer": str(Path(prep["pack"]) / "tokenizer"), "model_name": "qwen4-35b-a3b",
            "config": config, "vision_model": prep["trunk"] if picture_reader(c) else None}
