"""Pack SumoServe's four engines for download (the setup smaller than the install, on screen at once).

The setup does not carry the engines (0.74 GB CUDA 13, 0.93 GB CUDA 12, Intel's and AMD's, raw): its install step downloads only the
one this PC's card needs, or takes it from the same file beside the setup (an offline install, or a copied setup
folder). Run after stage.py, before build.cmd:

    python3 sumorun/scripts/engine_pack.py [--dist build/dist/SumoServe]

Writes build/installer/SumoServe-engine-<cuda13|cuda12|intel|amd>-<sha12>.7z, BESIDE the setup (a setup run from build/installer
finds it only there; anywhere else it falls through to the download), named by its
content, and an archive that already holds these very files is kept, so an unchanged engine keeps its file and address across
setups, and build/installer/engines.iss, the names,
SHA-256 and sizes sumo-setup.iss includes. The setup folder is the release: the archives go up with the setup
(EngineUrl in sumo-setup.iss), and a copy of the folder installs offline.
"""
from __future__ import annotations

import argparse
import hashlib
import re
import subprocess
import sys
import zlib
from pathlib import Path

REPO = Path(__file__).resolve().parents[2]
# what each archive holds; the picture reader (engine\sumoserve-vision.exe, CPU only) stays in the setup
ENGINES = {
    "cuda13": ("engine", ["sumoserve-engine.exe", "sumoserve-engine-fn.exe", "sumoserve-engine-inkling.exe", "sumoserve-engine-nemochonk.exe",
                          "sumoserve-engine-glimmer.exe",
                          "cublas64_13.dll", "cublasLt64_13.dll"]),
    "cuda12": ("engine-cuda12", ["sumoserve-engine.exe", "sumoserve-engine-inkling.exe", "sumoserve-engine-glimmer.exe", "cublas64_12.dll", "cublasLt64_12.dll",
                                 "cudart64_12.dll"]),
    "intel": ("engine-intel", None),          # all of it
    "amd": ("engine-amd", None),              # all of it, with its folders
}


def sha256(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        for block in iter(lambda: f.read(1 << 20), b""):
            h.update(block)
    return h.hexdigest()


def holds(archive: Path, src: Path, files: list[Path]) -> bool:
    """The archive has exactly these files: the names, sizes and CRCs in its own table."""
    table = subprocess.run(["7z", "l", "-slt", str(archive)], capture_output=True, text=True).stdout.split("----------", 1)[-1]
    packed = {m[1].replace("\\", "/"): (int(m[2]), m[3]) for m in re.finditer(r"^Path = (.+?)\r?$.*?^Size = (\d+).*?^CRC = ([0-9A-F]{8})", table, re.S | re.M)}
    if {f.relative_to(src).as_posix(): f.stat().st_size for f in files} != {name: size for name, (size, _) in packed.items()}:
        return False
    for f in files:
        crc = 0
        with f.open("rb") as fh:
            for block in iter(lambda: fh.read(1 << 20), b""):
                crc = zlib.crc32(block, crc)
        if f"{crc:08X}" != packed[f.relative_to(src).as_posix()][1]:
            return False
    return True


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("--dist", type=Path, default=REPO / "build" / "dist" / "SumoServe")
    ap.add_argument("--threads", type=int, default=4, help="7-Zip threads (never every core: the 10-11 hard reset)")
    a = ap.parse_args()
    out = REPO / "build" / "installer"
    out.mkdir(parents=True, exist_ok=True)
    defines = ["; written by sumorun/scripts/engine_pack.py: the engine archives sumo-setup.iss downloads"]
    for key, (folder, names) in ENGINES.items():
        src = a.dist / folder
        names = names or sorted(p.relative_to(src).as_posix() for p in src.rglob("*") if p.is_file())
        files = [src / n for n in names]
        missing = [str(f) for f in files or [src] if not f.is_file()]
        if missing:
            print(f"missing (run stage.py first): {missing}", file=sys.stderr)
            return 1
        final = next((old for old in sorted(out.glob(f"SumoServe-engine-{key}-*.7z")) if holds(old, src, files)), None)
        if final:
            digest = sha256(final)
        else:
            tmp = out / f"SumoServe-engine-{key}.7z.part"
            tmp.unlink(missing_ok=True)
            # the setup unpacks one file at a time; in a solid archive each file unpacks all those before it (AMD's 2,000 took over 15 minutes)
            apart = ["-ms=off"] if len(names) > 50 else []
            subprocess.run(["nice", "-n", "15", "7z", "a", "-t7z", "-m0=lzma2", "-mx=9", *apart, f"-mmt={a.threads}", "-bd", "-bso0",
                            str(tmp), *names], cwd=src, check=True)
            digest = sha256(tmp)
            final = out / f"SumoServe-engine-{key}-{digest[:12]}.7z"
            tmp.replace(final)
        for old in out.glob(f"SumoServe-engine-{key}-*.7z"):
            if old != final:
                old.unlink()
        raw = sum(f.stat().st_size for f in files)
        tag = "Engine" + key.removeprefix("cuda").capitalize()     # Engine13 / Engine12 / EngineIntel / EngineAmd
        defines += [f'#define {tag}Name "{final.name}"', f'#define {tag}Hash "{digest}"',
                    f'#define {tag}Bytes "{raw}"', f'#define {tag}Packed "{final.stat().st_size}"']
        print(f"{final.name}  {final.stat().st_size / 1e6:.0f} MB packed, {raw / 1e6:.0f} MB raw  sha256 {digest}")
    iss = REPO / "build" / "installer" / "engines.iss"
    iss.parent.mkdir(parents=True, exist_ok=True)
    iss.write_text("\n".join(defines) + "\n", encoding="utf-8")
    print(iss)
    return 0


if __name__ == "__main__":
    sys.exit(main())
