# Copyright Efficiency Solutions LLC. Licensed under the PolyForm Shield License 1.0.0 (see LICENSE.md).
"""DFlash 2, Qwen4's second drafter (the setting Drafting): whether this computer can run it, and its one download.

The files, sizes and SHA-256 are the engine's own pins (sumoserve_control/drafting.py, QWEN4_*). They download in the
background while the server runs (fetcher.Job), are packed for the engine and removed; every Qwen4 build uses the one
packed file in DATA_DIR\\dflash2. Until it is there, and when the download fails, the model runs with MTP."""
import os
import sys

from . import fetcher, hardware, models, paths

HOME = paths.DATA_DIR                             # the engine's name for the folder in it: drafting.FOLDER
JOB = fetcher.Job("sumorun-drafter")
MIN_CARD_GIB = 7.5                                # 8 GB, the least any Qwen4 build runs on
TITLE = "DFlash 2"


def _drafting():
    if str(paths.SERVER_DIR) not in sys.path:
        sys.path.append(str(paths.SERVER_DIR))
    from sumoserve_control import drafting
    return drafting


def problem(setup: dict) -> str | None:
    """Why DFlash 2 cannot run with this model on this computer, in words; None: it can."""
    model = models.CATALOG.get(setup.get("model") or "") or {}
    family = (setup.get("prepared") or {}).get("family") or model.get("family") or "qwen4"
    if family != "qwen4":
        return "DFlash 2 is for the Qwen4 models"
    hw = setup.get("hardware") or {}
    if hardware.engine_for(hw) == "metal":
        return "DFlash 2 is not on the Mac yet"
    maker = {"sycl": "Intel", "hip": "AMD"}.get(hardware.engine_for(hw))
    if maker:
        return f"DFlash 2 is not on {maker} cards yet"
    if hardware.engine_for(hw) != "cuda13":
        return "DFlash 2 needs an RTX 20-series or newer card"
    cards = [g for g in hw.get("gpus") or [] if tuple(g["cc"]) >= hardware.NEW_CC]
    if not cards:
        return "DFlash 2 needs an RTX 20-series or newer card"
    if max(g.get("vram_gib") or 0 for g in cards) < MIN_CARD_GIB:
        return f"DFlash 2 needs a card with {MIN_CARD_GIB + 0.5:.0f} GB or more"
    return None


def ready() -> bool:
    return _drafting().qwen4_pack_ready(HOME)


def used(choice: str, setup: dict) -> str:
    """The drafter a start with this choice uses."""
    return "mtp" if choice == "dflash2" and (problem(setup) or not ready()) else choice


def files() -> list:
    d = _drafting()
    base = (os.environ.get("SUMORUN_DRAFTER_URL") if paths.TEST else None) or \
        f"{models.HF_HOST}/{d.QWEN4_REPO}/resolve/{d.QWEN4_REVISION}/"
    return [{"url": base + name, "name": name, "bytes": size, "sha256": digest} for name, size, digest in d.QWEN4_FILES]


def _pack() -> None:
    from sumoserve_control import drafting_fetch
    drafting_fetch.pack_qwen4(HOME)


def start() -> dict:
    return JOB.start("dflash2", TITLE, files(), HOME / _drafting().FOLDER / "src-qwen4", on_done=_pack)


def view(values: dict, setup: dict) -> dict:
    """For the page: can it be chosen, is it here, its download, and what the person should know."""
    why, job = problem(setup), JOB.state()
    here = not why and ready()
    note = ""
    if values.get("drafting") == "dflash2" and not here:
        if why:
            note = f"{why}. MTP is used."
        elif job.get("state") == "failed":
            note = f"DFlash 2 could not be downloaded: {str(job.get('error')).rstrip('.')}. MTP is used."
        elif job.get("state") != "downloading":
            note = "DFlash 2 is not on this computer yet. MTP is used."
    return {"offered": not why, "why": why or "", "ready": here, "job": job, "note": note}
