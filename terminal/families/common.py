# Copyright Efficiency Solutions LLC. Licensed under the PolyForm Shield License 1.0.0 (see LICENSE.md).
"""What several families share."""
import sys
from pathlib import Path

BACKEND = "metal" if sys.platform == "darwin" else "cuda"


def backend(hw: dict) -> str:
    """The engine's kind for the cards the app picked."""
    makers = {g.get("maker") for g in hw.get("gpus") or []}
    return "sycl" if "intel" in makers else "hip" if "amd" in makers else BACKEND


def pinned(files: dict, repo: str, revision: str) -> list:
    """role -> (remote, bytes, sha256[, local name]) as the app's file rows."""
    return [{"role": role, "name": local[0] if local else Path(remote).name, "remote": remote, "bytes": size, "sha256": sha,
             "repo": repo, "revision": revision} for role, (remote, size, sha, *local) in files.items()]


def set_flag(args: list, flag: str, value=None) -> list:
    """args with `flag value` replaced (or added); value None removes the flag (and its value)."""
    out, i = [], 0
    while i < len(args):
        if args[i] == flag:
            i += 2 if (i + 1 < len(args) and not str(args[i + 1]).startswith("--")) else 1
            continue
        out.append(args[i])
        i += 1
    if value is True:
        out.append(flag)
    elif value is not None and value is not False:
        out += [flag, str(value)]
    return out


def picture_reader(c) -> str | None:
    """The picture file, when pictures are on and the separate picture reader is installed."""
    return c.files.get("mmproj") if c.vals["vision"] and c.vision_exe else None


def engine_flags(args: list, c) -> list:
    """The person's settings as the main engine's flags (Qwen4, Flash-Next)."""
    v = c.vals
    args = set_flag(args, "--kv", c.kv)                       # the person's level, never swapped for a default
    args = set_flag(args, "--vision", True if picture_reader(c) else None)
    if BACKEND == "metal":                                    # one memory: the engine shares it out by itself
        return args
    # an Intel card keeps the whole context: with part of it in RAM its answers changed
    in_ram = c.ctx >= 20480 and backend(c.hw) != "sycl"
    args = set_flag(args, "--kv-resident", min(int(v["kv_resident"]), c.ctx) if in_ram else None)
    args = set_flag(args, "--expert-cache", v["expert_cache"] or "auto")
    args = set_flag(args, "--prefill", int(v["prefill"]))
    return set_flag(args, "--vram-reserve-mib", int(v["vram_reserve_mib"]))


def tokenizer_there(pack: Path) -> bool:
    return (pack / "tokenizer" / "vocab.json").is_file()


def write_tokenizer(run, pack: Path, script: str, args: list) -> dict:
    """The tokenizer folder, made by one of the engine's tools."""
    if not tokenizer_there(pack):
        run.step("The tokenizer", 20)
        pack.parent.mkdir(parents=True, exist_ok=True)
        run.tool(["-c", f"import sys; sys.path.insert(0, 'tools'); {script}", *args], "the tokenizer")
        if not tokenizer_there(pack):
            raise RuntimeError(f"the tokenizer was not written to {pack / 'tokenizer'}; details in {run.log}")
    return {"tokenizer": str(pack / "tokenizer")}


def one_file_ready(prep: dict, files: dict) -> bool:
    """A family that reads its tokenizer and one model file."""
    return bool(prep.get("tokenizer") and Path(prep["tokenizer"]).exists() and files.get("shard1") and Path(files["shard1"]).is_file())


def two_files_ready(main: str | None, files: dict) -> bool:
    return bool(main and Path(main).exists() and files.get("shard2") and Path(files["shard2"]).is_file())
