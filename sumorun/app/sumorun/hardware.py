# Copyright Efficiency Solutions LLC. Licensed under the PolyForm Shield License 1.0.0 (see LICENSE.md).
"""What this PC has (read locally: NVIDIA's NVML from the driver, Windows' memory status, the disk), whether it can
run SumoServe, and the settings picked for it. Nothing here touches the network.

Minimum (the engine runs on small cards by keeping fewer experts on the card; its Windows floor is a 6 GB NVIDIA card):
an NVIDIA card with 6 GB, 16 GB of RAM, and room on the disk for the model and the files prepared from it. RTX 20 or
newer runs the engine in engine\\ (CUDA 13); a GTX 10-series (Pascal) or Volta card runs the one in engine-cuda12\\
(CUDA 12.9, the engine's SUMOSERVE_EXPERIMENTAL_SM60 build: CUDA 13 cannot run those cards). An Intel Arc B-series card runs
the one in engine-intel\\ (SYCL, a beta) and an AMD Radeon RX 6000, 7000 or 9000 card the one in engine-amd\\ (HIP, a beta),
in a PC whose NVIDIA card, if it has one, cannot run SumoServe.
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
# Intel's Arc B-series by PCI number: name, GB. The Intel engine has code for these cards only
ARC = {0xE20B: ("Intel Arc B580", 12), 0xE20C: ("Intel Arc B570", 10), 0xE211: ("Intel Arc Pro B60", 24), 0xE212: ("Intel Arc Pro B50", 16),
       0xE221: ("Intel Arc Pro B60", 24), 0xE222: ("Intel Arc Pro B65", 32), 0xE223: ("Intel Arc Pro B70", 32)}
ARC_A = {*range(0x5690, 0x56C2)}                                # the A-series
ARC_DRIVER_URL = "https://www.intel.com/content/www/us/en/download/785597/intel-arc-graphics-windows.html"
# AMD's cards by PCI number: name, architecture. The AMD engine has code for these architectures only
RADEON = {0x73BF: ("AMD Radeon RX 6800 / 6900 XT", "gfx1030"), 0x73AF: ("AMD Radeon RX 6900 XT", "gfx1030"), 0x73A5: ("AMD Radeon RX 6950 XT", "gfx1030"),
          0x73DF: ("AMD Radeon RX 6700 XT / 6750 XT", "gfx1031"), 0x73FF: ("AMD Radeon RX 6600", "gfx1032"), 0x73EF: ("AMD Radeon RX 6650 XT", "gfx1032"),
          0x744C: ("AMD Radeon RX 7900", "gfx1100"), 0x7448: ("AMD Radeon Pro W7900", "gfx1100"), 0x745E: ("AMD Radeon Pro W7800", "gfx1100"),
          0x747E: ("AMD Radeon RX 7700 XT / 7800 XT", "gfx1101"), 0x7480: ("AMD Radeon RX 7600", "gfx1102"),
          0x7550: ("AMD Radeon RX 9070", "gfx1201"), 0x7551: ("AMD Radeon AI PRO R9700", "gfx1201"), 0x7590: ("AMD Radeon RX 9060 XT", "gfx1200")}
RADEON_DRIVER_URL = "https://www.amd.com/en/support/download/drivers.html"
OTHERS = {"intel": "sycl", "amd": "hip"}         # maker -> its engine; NVIDIA's cards carry no maker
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


def pci_cards(maker: str = "10DE") -> list[int]:
    """The device numbers of a maker's cards in this PC, from the system itself: a card is here when no driver runs it."""
    if os.name == "nt":
        cfg, size, present = ctypes.windll.cfgmgr32, ctypes.c_ulong(), 0x101          # one bus, only what is plugged in
        if cfg.CM_Get_Device_ID_List_SizeW(ctypes.byref(size), "PCI", present) != 0:
            return []
        text = ctypes.create_unicode_buffer(size.value)
        if cfg.CM_Get_Device_ID_ListW("PCI", text, size.value, present) != 0:
            return []
        return [int(x, 16) for x in re.findall(rf"VEN_{maker}&DEV_([0-9A-F]{{4}})", text[:].upper())]
    out = []
    for d in Path("/sys/bus/pci/devices").glob("*"):
        try:
            if (d / "vendor").read_text().strip().upper() == f"0X{maker}":
                out.append(int((d / "device").read_text(), 16))
        except (OSError, ValueError):
            pass
    return out


def _windows_drivers(maker: str = "8086") -> dict:
    """A maker's cards as its Windows driver wrote them down: device number -> (GB of its memory, its name)."""
    import winreg
    out, at = {}, r"SYSTEM\CurrentControlSet\Control\Class\{4d36e968-e325-11ce-bfc1-08002be10318}"
    try:
        folder = winreg.OpenKey(winreg.HKEY_LOCAL_MACHINE, at)
    except OSError:
        return out
    for i in range(winreg.QueryInfoKey(folder)[0]):
        try:
            with winreg.OpenKey(folder, winreg.EnumKey(folder, i)) as key:
                found = re.search(rf"VEN_{maker}&DEV_([0-9A-F]{{4}})", winreg.QueryValueEx(key, "MatchingDeviceId")[0].upper())
                if found:
                    size = winreg.QueryValueEx(key, "HardwareInformation.qwMemorySize")[0]
                    gib = round((int.from_bytes(size, "little") if isinstance(size, bytes) else size) / GIB, 1)
                    out[int(found[1], 16)] = gib, str(winreg.QueryValueEx(key, "DriverDesc")[0])
        except OSError:
            continue
    return out


def _arc_driven() -> bool:
    """Linux: Intel's compute driver is installed and this user may open the card."""
    libs = [Path(d) / "libze_intel_gpu.so.1" for d in ("/usr/lib/x86_64-linux-gnu", "/usr/lib64", "/usr/lib", "/usr/local/lib")]
    return any(p.exists() for p in libs) and any(os.access(p, os.R_OK | os.W_OK) for p in Path("/dev/dri").glob("renderD*"))


def arc_cards(pci: list[int] | None = None) -> list[dict]:
    """The Intel Arc B-series cards Intel's driver runs, in the shape of gpus()."""
    here = [d for d in (pci_cards("8086") if pci is None else pci) if d in ARC]
    if not here:
        return []
    drivers = _windows_drivers() if os.name == "nt" else None
    if drivers is None and not _arc_driven():
        return []
    cards = [(ARC[d][0], (drivers or {}).get(d, (0, ""))[0] or float(ARC[d][1])) for d in here if drivers is None or d in drivers]
    return [{"index": i, "name": name, "vram_gib": gib, "vram_free_gib": None, "cc": [0, 0], "maker": "intel"} for i, (name, gib) in enumerate(cards)]


def arc_help(seen: list, pci: list[int]) -> str:
    """What an Intel Arc card in this PC needs before SumoServe can use it."""
    here = [d for d in pci if d in ARC]
    if len(here) > len(seen):
        name = ARC[here[0]][0]
        if os.name == "nt":
            return f"This PC has an {name}, but Intel's driver does not run it. Install Intel's driver: {ARC_DRIVER_URL}, then restart the PC."
        return (f"This PC has an {name}, but Intel's compute driver is missing or this user may not use the card. Ubuntu: sudo apt install "
                "libze-intel-gpu1 intel-opencl-icd, then sudo usermod -aG render $USER, then restart the PC.")
    if not here and ARC_A & set(pci):
        return "This PC has an Intel Arc A-series card. SumoServe runs on the B-series only."
    return ""


def _radeon_memory() -> dict:
    """Linux: the cards AMD's kernel driver runs and this user may use for computing: device number -> (GB of its memory, "")."""
    if not os.access("/dev/kfd", os.R_OK | os.W_OK):
        return {}
    out = {}
    for d in Path("/sys/bus/pci/devices").glob("*"):
        try:
            if (d / "vendor").read_text().strip() == "0x1002":
                out[int((d / "device").read_text(), 16)] = round(int((d / "mem_info_vram_total").read_text()) / GIB, 1), ""
        except (OSError, ValueError):
            continue
    return out


def radeon_cards(pci: list[int] | None = None) -> list[dict]:
    """The AMD cards the AMD engine has code for and AMD's driver runs, in the shape of gpus()."""
    here = [d for d in (pci_cards("1002") if pci is None else pci) if d in RADEON]
    if not here:
        return []
    drivers = _windows_drivers("1002") if os.name == "nt" else _radeon_memory()
    return [{"index": i, "name": drivers[d][1] or RADEON[d][0], "vram_gib": drivers[d][0], "vram_free_gib": None, "cc": [0, 0], "maker": "amd",
             "arch": RADEON[d][1]} for i, d in enumerate(d for d in here if d in drivers)]


def radeon_help(seen: list, pci: list[int]) -> str:
    """What an AMD card in this PC needs before SumoServe can use it."""
    here = [d for d in pci if d in RADEON]
    if len(here) <= len(seen):
        return ""
    name = RADEON[here[0]][0]
    if os.name == "nt":
        return f"This PC has an {name}, but AMD's driver does not run it. Install AMD's driver: {RADEON_DRIVER_URL}, then restart the PC."
    return (f"This PC has an {name}, but this user may not use it for computing. Run: sudo usermod -aG render,video $USER, "
            "then restart the PC.")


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
    seen, intel, amd = gpus(), pci_cards("8086"), pci_cards("1002")
    arcs, radeons = arc_cards(intel), radeon_cards(amd)
    others = "" if card({"gpus": seen}) else radeon_help(radeons, amd) or arc_help(arcs, intel)
    return {"gpus": seen + radeons + arcs, "ram": ram(), "driver_help": driver_help(seen, pci_cards()) or others,
            "disk_free_gib": disk_free_gib(data_path) if data_path else None}


def _old_engine() -> bool:
    from . import paths
    return paths.ENGINE12_EXE.is_file()


def min_cc() -> tuple:
    return OLD_CC if _old_engine() else NEW_CC


def maker(gpu: dict | None) -> str:
    """"intel", "amd", or "" for an NVIDIA card."""
    return (gpu or {}).get("maker") or ""


def usable(hw: dict) -> list[dict]:
    """The cards SumoServe can run on, with the engines installed."""
    from . import paths
    floor, here = min_cc(), {"intel": paths.ENGINE_INTEL_EXE.is_file(), "amd": paths.ENGINE_AMD_EXE.is_file()}
    return [g for g in hw.get("gpus") or [] if (here[maker(g)] if maker(g) else tuple(g["cc"]) >= floor)]


def card(hw: dict) -> dict | None:
    """The card the model runs on: one engine runs either the newer cards or the older ones. The newer one, unless it is too small and
    the older one is not, or the older one is a V100 with more memory and the newer one has less than 16 GB. An AMD or Intel
    card runs it when no NVIDIA card can, the one with more memory."""
    def best(cards):
        return max(cards, key=lambda g: (round(g["vram_gib"]), g["cc"]), default=None)
    cards, floor = usable(hw), MIN_VRAM_GIB - 0.3
    other = best([g for g in cards if maker(g)])
    cards = [g for g in cards if not maker(g)]
    if other and not any(g["vram_gib"] >= floor for g in cards):
        return other
    new, old = best([g for g in cards if tuple(g["cc"]) >= NEW_CC]), best([g for g in cards if tuple(g["cc"]) < NEW_CC])
    if not (new and old):
        return new or old
    if new["vram_gib"] < floor <= old["vram_gib"]:
        return old
    v100 = best([g for g in cards if VOLTA <= tuple(g["cc"]) < NEW_CC])
    return v100 if v100 and new["vram_gib"] < 15.5 and v100["vram_gib"] > new["vram_gib"] + 1 else new


def engine_for(hw: dict) -> str:
    """"cuda13" (engine\\) for an RTX 20 or newer card, "cuda12" (engine-cuda12\\) for an older one, "sycl" (engine-intel\\) for
    an Intel one, "hip" (engine-amd\\) for an AMD one."""
    c = card(hw)
    if maker(c):
        return OTHERS[maker(c)]
    return "cuda12" if c and tuple(c["cc"]) < NEW_CC else "cuda13"


def one_kind(hw: dict, gpu: str = "") -> tuple[dict, str]:
    """The hardware with only the cards the engine can use, and the card's number for it. "gpu" is the person's own choice."""
    c = card(hw)
    cards = [g for g in hw.get("gpus") or [] if maker(g) == maker(c)]
    hw = {**hw, "gpus": cards}
    if gpu:
        mine = [g for g in cards if str(g.get("index")) in [x.strip() for x in str(gpu).split(",")]]
        return ({**hw, "gpus": mine} if mine else hw), gpu
    if not c or maker(c) or len({tuple(g["cc"]) >= NEW_CC for g in cards}) < 2:
        return hw, ""
    return {**hw, "gpus": [c]}, str(c.get("index", 0))


def problems(hw: dict) -> list[str]:
    """The reasons this PC cannot run SumoServe (empty = it can)."""
    out = []
    cards, best = usable(hw), card(hw)
    oldest = "GTX 10" if _old_engine() else "RTX 20"
    if not hw.get("gpus"):
        out.append(f"no NVIDIA graphics card found (SumoServe needs an NVIDIA {oldest}-series or newer, an AMD Radeon RX 6000, "
                   "7000 or 9000, or an Intel Arc B-series card)")
    elif not cards:
        g = max(hw["gpus"], key=lambda g: (bool(maker(g)), g["cc"]))
        get = "run: sudo apt update && sudo apt install sumoserve-radeon, then open SumoServe again" if maker(g) == "amd" and os.name != "nt" \
            else "run SumoServe's setup again"
        out.append(f"the engine for this graphics card ({g['name']}) is not installed ({get})"
                   if maker(g) or tuple(g["cc"]) >= OLD_CC and not _old_engine() else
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
