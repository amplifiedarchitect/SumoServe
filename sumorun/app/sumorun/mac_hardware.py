# Copyright Efficiency Solutions LLC. Licensed under the PolyForm Shield License 1.0.0 (see LICENSE.md).
"""What this Mac has, whether it can run SumoServe, and the settings picked for it: hardware.py's answers for macOS. An Apple
chip has one memory for the model, the context and every other program. The engine keeps a model in it that fits in its share
and reads the experts of a larger one from the SSD.

The memory rule comes from measurements of the engine (int8 context): one chat takes 1.27 GB at 32K tokens and 4.73 GB at 128K, a
straight line, and the engine and the model together stay below 70% of the memory.
"""
import platform
import subprocess
from pathlib import Path

MIN_MACOS = 15                                  # the engine keeps its memory in a Metal residency set
MIN_RAM_GIB = 16.0
SHARE = 0.70                                    # of the memory, for the engine
WORK_GB = 1.6                                   # the engine besides the model and the chats
CHAT_GB, CHAT_GB_PER_K = 0.12, 0.036            # one chat, and what each 1,024 tokens of its context add
MODEL_GB = 21.0                                 # the recommended Qwen4 build, before a model is chosen


def _sysctl(name: str) -> str:
    return subprocess.run(["sysctl", "-n", name], capture_output=True, text=True).stdout.strip()


def survey(data_path=None) -> dict:
    from .hardware import GIB, disk_free_gib
    total = round(int(_sysctl("hw.memsize")) / GIB, 1)
    return {"gpus": [{"index": 0, "name": _sysctl("machdep.cpu.brand_string"), "vram_gib": total}], "ram": {"total_gib": total},
            "apple_chip": _sysctl("hw.optional.arm64") == "1", "macos": platform.mac_ver()[0],
            "disk_free_gib": disk_free_gib(data_path) if data_path else None}


def engine_for(hw: dict) -> str:
    return "metal"


def one_kind(hw: dict, gpu: str = "") -> tuple[dict, str]:
    return hw, gpu


def problems(hw: dict) -> list[str]:
    """The reasons this Mac cannot run SumoServe (empty = it can)."""
    out = []
    if not hw["apple_chip"]:
        out.append(f"it has an Intel processor ({hw['gpus'][0]['name']}), and SumoServe needs an Apple chip (M1 or newer)")
    if int(hw["macos"].split(".")[0]) < MIN_MACOS:
        out.append(f"it runs macOS {hw['macos']}, and SumoServe needs macOS {MIN_MACOS} or newer")
    if hw["ram"]["total_gib"] < MIN_RAM_GIB:
        out.append(f"not enough memory: {hw['ram']['total_gib']:g} GB found, {MIN_RAM_GIB:g} GB needed")
    return out


def chats(hw: dict, model_gb: float, context: int) -> int:
    """How many chats of this length fit beside the model; 0 = the model itself is read from the SSD."""
    room = SHARE * hw["ram"]["total_gib"] * 1.073741824 - model_gb - WORK_GB
    return max(0, int(room / (CHAT_GB + CHAT_GB_PER_K * context / 1024)))


def pick(hw: dict) -> dict:
    """The longest context, up to 256K, that fits beside the recommended model. A Mac that reads the model from the SSD gets 64K: an
    agent's instructions and one long file fill 32K, and 64K writes 10% slower there (M4, 16 GB: 16.5 and 15.0 tokens a second)."""
    fits = [c for c in (128, 256) if chats(hw, MODEL_GB, c * 1024)]
    return {"context_length": max(fits, default=64) * 1024}


def parallel(asked: int, hw: dict, files: dict, context: int) -> int:
    """The chats to run at once: what the person asked for, as far as this Mac's memory goes."""
    return max(1, min(asked, chats(hw, Path(files["shard1"]).stat().st_size / 1e9, context)))
