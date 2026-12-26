# Copyright Efficiency Solutions LLC. Licensed under the PolyForm Shield License 1.0.0 (see ../../LICENSE.md).
"""What a release holds for each system: the package people download, the staged app and its engines."""
from dataclasses import dataclass
from pathlib import Path

BUILD = Path(__file__).resolve().parents[2] / "build"
INSTALLER = BUILD / "installer"                  # the release folder


@dataclass(frozen=True)
class System:
    os: str                                      # its name in the update feed
    package: str
    dist: Path                                   # the folder that holds server/ and the engines
    engines: dict                                # kind of card -> folder
    component: str                               # a component's file: its id and version
    exe: str = ""


CUDA = {"cuda13": "engine", "cuda12": "engine-cuda12"}
SYSTEMS = {
    "windows": System("windows", "SumoServe-Setup-{}.exe", BUILD / "dist/SumoServe", CUDA, "SumoServe-{}-{}.zip", ".exe"),
    "mac": System("macos", "SumoServe-{}-arm64.dmg", BUILD / "mac-arm64/dist/SumoServe.app/Contents/Resources", {"metal": "engine"},
                  "SumoServe-mac-{}-{}.zip"),
    "linux": System("linux", "SumoServe-{}-linux-x64.tar.xz", BUILD / "linux-x64/dist/SumoServe", CUDA, "SumoServe-linux-{}-{}.zip"),
}


def packages(version: str) -> dict:
    """The packages of this version in the release folder, by system."""
    paths = {name: INSTALLER / s.package.format(version) for name, s in SYSTEMS.items()}
    return {name: p for name, p in paths.items() if p.is_file()}
