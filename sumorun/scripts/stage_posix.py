#!/usr/bin/env python3
"""Assemble SumoServe for macOS or Linux from what the build made (build_posix.sh):

    python3 sumorun/scripts/stage_posix.py --system mac|linux --build build/mac-arm64

macOS: <build>/dist/SumoServe.app, Linux: <build>/dist/SumoServe/. The files are the ones stage.py lists, with these differences:
    the launcher          Contents/MacOS/SumoServe on macOS, SumoServe on Linux; on macOS all the rest is in Contents/Resources
    runtime/              Python 3.12 (python-build-standalone with requirements.txt); its program is bin/sumoserve-server
    engine/               the build's engine folder as it is; on Linux also engine-cuda12/, for older cards, and
                          engine-intel/

The Python files are compiled here: the app never writes into its own folder. Run it with the runtime's own Python version.
Also writes <build>/dist/manifest.json.
"""
from __future__ import annotations

import argparse
import compileall
import os
import plistlib
import shutil
import sys
from pathlib import Path
from py_compile import PycInvalidationMode

from stage import (REPO, SITE_DROP, STDLIB_DROP, copytree, fail, stage_app, stage_assets, stage_cuda_licenses, stage_licenses,
                   stage_server, write_manifest)

sys.path.insert(0, str(REPO / "sumorun" / "app"))
from sumorun import PRODUCT, __version__  # noqa: E402

BUNDLE_ID, MIN_MACOS = "com.amplifiedarchitect.sumoserve", "15.0"
LIB = Path("lib") / "python3.12"
ENGINES = {"mac": ("engine",), "linux": ("engine", "engine-cuda12", "engine-intel")}
RUNTIME_KEEP = {"bin", "lib"}                         # at the runtime's top
TCL = ("tcl", "tk", "itcl", "thread", "libtcl", "libtk")          # tkinter's libraries, beside lib/python3.12


def stage_runtime(src: Path, dst: Path) -> None:
    def skip(p: Path) -> bool:
        rel = p.relative_to(src)
        if len(rel.parts) == 1:
            return p.name not in RUNTIME_KEEP
        if rel.parts[0] == "bin":
            return True
        if rel.parent == Path("lib"):
            return p.name == "pkgconfig" or p.name.startswith(TCL)
        if rel.parent == LIB / "site-packages":
            return bool(SITE_DROP.match(p.name)) or p.name == "bin"
        if rel.parent == LIB / "lib-dynload":
            return p.name.startswith("_tkinter")
        return LIB in rel.parents and (rel.relative_to(LIB).as_posix() in STDLIB_DROP or p.name.startswith("config-3.12"))

    copytree(src, dst, skip)
    (dst / "bin").mkdir(exist_ok=True)
    shutil.copy2((src / "bin" / "python3.12").resolve(), dst / "bin" / "sumoserve-server")


def info_plist() -> bytes:
    return plistlib.dumps({
        "CFBundleIdentifier": BUNDLE_ID, "CFBundleName": PRODUCT, "CFBundleDisplayName": PRODUCT, "CFBundleExecutable": PRODUCT,
        "CFBundleIconFile": "sumo-run.icns", "CFBundlePackageType": "APPL", "CFBundleInfoDictionaryVersion": "6.0",
        "CFBundleShortVersionString": __version__, "CFBundleVersion": __version__, "LSMinimumSystemVersion": MIN_MACOS,
        "LSUIElement": True,                          # the menu bar icon only: no Dock icon, no window
        "LSApplicationCategoryType": "public.app-category.developer-tools", "NSHighResolutionCapable": True,
        "NSAppleEventsUsageDescription": "SumoServe brings the tab its page is open in to the front, so it opens no second one.",
        "NSHumanReadableCopyright": "Copyright Efficiency Solutions LLC"})


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("--system", choices=("mac", "linux"), required=True)
    ap.add_argument("--build", type=Path, required=True)
    a = ap.parse_args()
    if sys.version_info[:2] != (3, 12):
        fail("needs Python 3.12, as in the runtime")
    dist = a.build / "dist"
    root = dist / (f"{PRODUCT}.app" if a.system == "mac" else PRODUCT)
    for need in ("launcher/SumoServe", "runtime/bin/python3.12", *ENGINES[a.system]):
        if not (a.build / need).exists():
            fail(f"missing {a.build / need}")
    shutil.rmtree(root, ignore_errors=True)
    if a.system == "mac":
        files, program, icon = root / "Contents" / "Resources", root / "Contents" / "MacOS" / PRODUCT, "sumo-run.icns"
        files.mkdir(parents=True)
        (root / "Contents" / "Info.plist").write_bytes(info_plist())
    else:
        files, program, icon = root, root / PRODUCT, "sumo-run-tray.png"
    program.parent.mkdir(parents=True, exist_ok=True)
    shutil.copy2(a.build / "launcher" / PRODUCT, program)
    stage_runtime(a.build / "runtime", files / "runtime")
    stage_app(files / "app")
    n_server = stage_server(files / "server")
    for engine in ENGINES[a.system]:
        copytree(a.build / engine, files / engine)
    stage_assets(files / "assets", files / "server" / "serve" / "web", icon)
    if a.system == "mac":
        shutil.move(files / "assets" / icon, files / icon)
    n_pkgs = stage_licenses(files / "licenses", files / "runtime" / LIB / "LICENSE.txt", files / "runtime" / LIB / "site-packages")
    if a.system == "linux":
        stage_cuda_licenses(files / "licenses", Path(os.environ["CUDA13"]), Path(os.environ["CUDA12"]))
    if not compileall.compile_dir(files, quiet=1, stripdir=files, invalidation_mode=PycInvalidationMode.UNCHECKED_HASH):
        fail("a Python file does not compile")
    m = write_manifest(root)
    print(f"staged {root}: {m['files']} files, {m['bytes'] / 2**20:.0f} MiB; server files {n_server}; python packages {n_pkgs}")


if __name__ == "__main__":
    main()
