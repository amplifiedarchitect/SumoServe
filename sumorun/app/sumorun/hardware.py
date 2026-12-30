# Copyright Efficiency Solutions LLC. Licensed under the PolyForm Shield License 1.0.0 (see LICENSE.md).
"""What this PC has (read locally: NVIDIA's NVML from the driver, Windows' memory status, the disk), whether it can
run SumoServe, and the settings picked for it. Nothing here touches the network.

Minimum (the engine runs on small cards by keeping fewer experts on the card; its Windows floor is a 6 GB NVIDIA card):
an NVIDIA card with 6 GB, 16 GB of RAM, and room on the disk for the model and the files prepared from it. RTX 20 or
newer runs the engine in engine\\ (CUDA 13); a GTX 10-series (Pascal) or Volta card runs the one in engine-cuda12\\
(CUDA 12.9, the engine's SUMOSERVE_EXPERIMENTAL_SM60 build: CUDA 13 cannot run those cards).
Without engine-cuda12\\ the floor is RTX 20. A PC below it gets the message: "Your PC does not
meet the minimum requirements for SumoServe. Reason: ..." with the reasons filled in. A Mac has its own rules: mac_hardware.py.
"""
import ctypes
import os
import re
import shutil
import sys
from pathlib import Path

from . import system

GIB = 1024 ** 3
MIN_VRAM_GIB = 6.0
MIN_RAM_GIB = 16.0
NEW_CC = (7, 5)              # RTX 20 (Turing): the CUDA 13 engine
VOLTA = (7, 0)               # Tesla V100
OLD_CC = (6, 0)              # Pascal (GTX 10 series, P100) and Volta: the CUDA 12 engine, when it is installed
# NVIDIA's last Windows driver for the V100, and the older cards in it
DRIVER = "582.99"
DRIVER_URL = f"https://us.download.nvidia.com/tesla/{DRIVER}/{DRIVER}-data-center-tesla-desktop-win10-win11-64bit-dch-international.exe"
TESLA = {0x1B38, 0x1BB3, 0x1DB1, 0x1DB3, 0x1DB4, 0x1DB5, 0x1DB6, 0x1DF0, 0x1DF2, 0x1DF6}
ENGINE_BASE_GIB = 10.0       # RAM the engine takes besides the context cache (PLE pages, pinned staging, vision, server)


def _nvml():
    names = ["nvml.dll", str(Path(os.environ.get("SystemRoot", r"C:\Windows")) / "System32" / "nvml.dll"),
             r"C:\Program Files\NVIDIA Corporation\NVSMI\nvml.dll"] if os.name == "nt" else ["libnvidia-ml.so.1"]
    for n in names:
        try:
            return ctypes.CDLL(n)
        except OSError:
            continue
    return None


class _Mem(ctypes.Structure):
    _fields_ = [("total", ctypes.c_ulonglong), ("free", ctypes.c_ulonglong), ("used", ctypes.c_ulonglong)]


def gpus() -> list[dict]:
    lib = _nvml()
    if lib is None or lib.nvmlInit_v2() != 0:
        return []
    out = []
    try:
        n = ctypes.c_uint()
        if lib.nvmlDeviceGetCount_v2(ctypes.byref(n)) != 0:
            return []
        for i in range(n.value):
            h = ctypes.c_void_p()
            if lib.nvmlDeviceGetHandleByIndex_v2(i, ctypes.byref(h)) != 0:
                continue
            name = ctypes.create_string_buffer(96)
            lib.nvmlDeviceGetName(h, name, 96)
            mem = _Mem()
            lib.nvmlDeviceGetMemoryInfo(h, ctypes.byref(mem))
            major, minor = ctypes.c_int(), ctypes.c_int()
            lib.nvmlDeviceGetCudaComputeCapability(h, ctypes.byref(major), ctypes.byref(minor))
            out.append({"index": i, "name": name.value.decode(errors="replace"),
                        "vram_gib": round(mem.total / GIB, 1), "vram_free_gib": round(mem.free / GIB, 1),
                        "cc": [major.value, minor.value]})
    finally:
        lib.nvmlShutdown()
    return out


def ram() -> dict:
    if os.name == "nt":
        class MS(ctypes.Structure):
            _fields_ = [("dwLength", ctypes.c_ulong), ("dwMemoryLoad", ctypes.c_ulong),
                        ("ullTotalPhys", ctypes.c_ulonglong), ("ullAvailPhys", ctypes.c_ulonglong),
                        ("ullTotalPageFile", ctypes.c_ulonglong), ("ullAvailPageFile", ctypes.c_ulonglong),
                        ("ullTotalVirtual", ctypes.c_ulonglong), ("ullAvailVirtual", ctypes.c_ulonglong),
                        ("ullAvailExtendedVirtual", ctypes.c_ulonglong)]
        m = MS()
        m.dwLength = ctypes.sizeof(MS)
        ctypes.windll.kernel32.GlobalMemoryStatusEx(ctypes.byref(m))
        return {"total_gib": round(m.ullTotalPhys / GIB, 1), "free_gib": round(m.ullAvailPhys / GIB, 1)}
    pages, size = os.sysconf("SC_PHYS_PAGES"), os.sysconf("SC_PAGE_SIZE")
    return {"total_gib": round(pages * size / GIB, 1), "free_gib": round(os.sysconf("SC_AVPHYS_PAGES") * size / GIB, 1)}


def disk_free_gib(path) -> float:
    p = Path(path)
    while not p.exists() and p.parent != p:
        p = p.parent
    return round(shutil.disk_usage(p).free / GIB, 1)


def pci_cards() -> list[int]:
    """The NVIDIA device numbers in this PC, from the system itself: a card is here when no driver runs it."""
    if os.name == "nt":
        cfg, size, present = ctypes.windll.cfgmgr32, ctypes.c_ulong(), 0x101          # one bus, only what is plugged in
        if cfg.CM_Get_Device_ID_List_SizeW(ctypes.byref(size), "PCI", present) != 0:
            return []
        text = ctypes.create_unicode_buffer(size.value)
        if cfg.CM_Get_Device_ID_ListW("PCI", text, size.value, present) != 0:
            return []
        return [int(x, 16) for x in re.findall(r"VEN_10DE&DEV_([0-9A-F]{4})", text[:].upper())]
    out = []
    for d in Path("/sys/bus/pci/devices").glob("*"):
        try:
            if (d / "vendor").read_text().strip() == "0x10de":
                out.append(int((d / "device").read_text(), 16))
        except (OSError, ValueError):
            pass
    return out


def driver_help(seen: list, pci: list[int]) -> str:
    """What to install when an older card is in the PC and NVIDIA's driver does not run it: driver 580 is the last one for it."""
    old = [d for d in pci if d in range(0x1B00, 0x1E00)]           # GTX 10 series and its Tesla cards, V100
    if len(old) <= sum(OLD_CC <= tuple(g["cc"]) < NEW_CC for g in seen):
        return ""
    volta, tesla = [d for d in old if d >= 0x1D80], [d for d in old if d in TESLA]
    name = "a Tesla V100" if set(volta) & set(tesla) else "a Volta card" if volta else "a Tesla P40 or P4" if tesla else "a GTX 10-series card"
    if os.name == "nt":
        what = f"driver {DRIVER}: {DRIVER_URL}" if tesla else "driver 582 for this card: https://www.nvidia.com/en-us/drivers/"
    else:
        what = "driver 580 (Ubuntu: sudo apt install nvidia-driver-580)"
    return f"This PC has {name}, but NVIDIA's driver does not run it. Drivers newer than 580 leave this card out. Install NVIDIA's {what}, then restart the PC."


def survey(data_path=None) -> dict:
    seen = gpus()
    return {"gpus": seen, "ram": ram(), "driver_help": driver_help(seen, pci_cards()),
            "disk_free_gib": disk_free_gib(data_path) if data_path else None}


def _old_engine() -> bool:
    from . import paths
    return paths.ENGINE12_EXE.is_file()


def min_cc() -> tuple:
    return OLD_CC if _old_engine() else NEW_CC


def usable(hw: dict) -> list[dict]:
    """The cards SumoServe can run on, with the engines installed."""
    floor = min_cc()
    return [g for g in hw.get("gpus") or [] if tuple(g["cc"]) >= floor]


def card(hw: dict) -> dict | None:
    """The card the model runs on: one engine runs either the newer cards or the older ones. The newer one, unless it is too small and
    the older one is not, or the older one is a V100 with more memory and the newer one has less than 16 GB."""
    def best(cards):
        return max(cards, key=lambda g: (round(g["vram_gib"]), g["cc"]), default=None)
    cards = usable(hw)
    new, old = best([g for g in cards if tuple(g["cc"]) >= NEW_CC]), best([g for g in cards if tuple(g["cc"]) < NEW_CC])
    if not (new and old):
        return new or old
    floor = MIN_VRAM_GIB - 0.3
    if new["vram_gib"] < floor <= old["vram_gib"]:
        return old
    v100 = best([g for g in cards if VOLTA <= tuple(g["cc"]) < NEW_CC])
    return v100 if v100 and new["vram_gib"] < 15.5 and v100["vram_gib"] > new["vram_gib"] + 1 else new


def engine_for(hw: dict) -> str:
    """"cuda13" (engine\\) for an RTX 20 or newer card, "cuda12" (engine-cuda12\\) for an older one."""
    c = card(hw)
    return "cuda12" if c and tuple(c["cc"]) < NEW_CC else "cuda13"


def one_kind(hw: dict, gpu: str = "") -> tuple[dict, str]:
    """The hardware with only the cards the engine can use, and the card's number for it. "gpu" is the person's own choice."""
    cards = hw.get("gpus") or []
    if gpu:
        mine = [g for g in cards if str(g.get("index")) in [x.strip() for x in str(gpu).split(",")]]
        return ({**hw, "gpus": mine} if mine else hw), gpu
    c = card(hw)
    if not c or len({tuple(g["cc"]) >= NEW_CC for g in cards}) < 2:
        return hw, ""
    return {**hw, "gpus": [c]}, str(c.get("index", 0))


def problems(hw: dict) -> list[str]:
    """The reasons this PC cannot run SumoServe (empty = it can)."""
    out = []
    cards, best = usable(hw), card(hw)
    oldest = "GTX 10" if _old_engine() else "RTX 20"
    if not hw.get("gpus"):
        out.append(f"no NVIDIA graphics card found (SumoServe needs an NVIDIA {oldest}-series or newer)")
    elif not cards:
        g = max(hw["gpus"], key=lambda g: g["cc"])
        out.append(f"the engine for this graphics card ({g['name']}) is not installed (run SumoServe's setup again)"
                   if tuple(g["cc"]) >= OLD_CC and not _old_engine() else
                   f"the graphics card ({g['name']}) is older than the {oldest} series")
    elif best["vram_gib"] < MIN_VRAM_GIB - 0.3:
        out.append(f"not enough graphics memory (VRAM): {best['vram_gib']:g} GB found, "
                   f"{MIN_VRAM_GIB:g} GB needed")
    if hw["ram"]["total_gib"] < MIN_RAM_GIB - 0.6:
        out.append(f"not enough RAM: {hw['ram']['total_gib']:g} GB found, {MIN_RAM_GIB:g} GB needed")
    return out


def refusal(reasons: list[str]) -> str:
    return f"Your {system.COMPUTER} does not meet the minimum requirements for SumoServe. Reason: " + "; ".join(reasons) + "."


def pick(hw: dict) -> dict:
    """Settings picked for this PC: the context length the RAM carries at compression None (the default), and the
    share of the context kept on the card."""
    from . import compression
    total = hw["ram"]["total_gib"]
    budget = total - 8.0 - ENGINE_BASE_GIB          # Windows' 8 GiB reserve and the engine's own share
    ctx = 32 * 1024
    for c in (64, 128, 256):                        # 256K default ceiling; 512K / 1M are the person's choice
        if compression.kv_gib("none", c * 1024) <= budget * 0.5:
            ctx = c * 1024
    vram = (card(hw) or {"vram_gib": 0})["vram_gib"]
    return {"context_length": ctx, "kv_resident": 32768 if vram >= 16 else 20480, **ram_keep(hw)}


def ram_keep(hw: dict) -> dict:
    """RAM kept free on a PC with 32 GB or less: the usual 8 GiB would send part of the experts to the disk."""
    total = (hw.get("ram") or {}).get("total_gib") or 0
    return {"ram_keep_gib": 4} if 0 < total < 40 else {}


def parallel(asked: int, hw: dict, files: dict, context: int) -> int:
    """The chats to run at once: the engine itself makes them fit on the card."""
    return asked


if sys.platform == "darwin":
    from .mac_hardware import engine_for, one_kind, parallel, pick, problems, survey  # noqa: F811
