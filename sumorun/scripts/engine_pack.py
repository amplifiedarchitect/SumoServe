"""Pack SumoServe's two engines for download (the setup smaller than the install, on screen at once).

The setup does not carry the engines (0.74 GB CUDA 13 and 0.93 GB CUDA 12 raw): its install step downloads only the
one this PC's card needs, or takes it from the same file beside the setup (an offline install, or a copied setup
folder). Run after stage.py, before build.cmd:

    python3 sumorun/scripts/engine_pack.py [--dist build/dist/SumoServe]

Writes build/installer/SumoServe-engine-<cuda13|cuda12>-<sha12>.7z, BESIDE the setup (a setup run from build/installer
finds it only there; anywhere else it falls through to the download), named by its
content so an unchanged engine keeps its file and address across setups, and build/installer/engines.iss, the names,
SHA-256 and sizes sumo-setup.iss includes. The setup folder is the release: the two archives go up with the setup
(EngineUrl in sumo-setup.iss), and a copy of the folder installs offline.
"""
from __future__ import annotations

import argparse
import hashlib
import subprocess
import sys
from pathlib import Path

REPO = Path(__file__).resolve().parents[2]
# what each archive holds; the picture reader (engine\sumoserve-vision.exe, CPU only) stays in the setup
ENGINES = {
    "cuda13": ("engine", ["sumoserve-engine.exe", "sumoserve-engine-fn.exe", "sumoserve-engine-inkling.exe", "sumoserve-engine-nemochonk.exe",
                          "sumoserve-engine-glimmer.exe",
                          "cublas64_13.dll", "cublasLt64_13.dll"]),
    "cuda12": ("engine-cuda12", ["sumoserve-engine.exe", "sumoserve-engine-inkling.exe", "sumoserve-engine-glimmer.exe", "cublas64_12.dll", "cublasLt64_12.dll",
                                 "cudart64_12.dll"]),
}


def sha256(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        for block in iter(lambda: f.read(1 << 20), b""):
            h.update(block)
    return h.hexdigest()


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
        files = [src / n for n in names]
        missing = [str(f) for f in files if not f.is_file()]
        if missing:
            print(f"missing (run stage.py first): {missing}", file=sys.stderr)
            return 1
        tmp = out / f"SumoServe-engine-{key}.7z.part"
        tmp.unlink(missing_ok=True)
        subprocess.run(["nice", "-n", "15", "7z", "a", "-t7z", "-m0=lzma2", "-mx=9", f"-mmt={a.threads}", "-bd", "-bso0",
                        str(tmp), *names], cwd=src, check=True)
        digest = sha256(tmp)
        final = out / f"SumoServe-engine-{key}-{digest[:12]}.7z"
        for old in out.glob(f"SumoServe-engine-{key}-*.7z"):
            if old != final:
                old.unlink()
        tmp.replace(final)
        raw = sum(f.stat().st_size for f in files)
        tag = key.capitalize().replace("Cuda", "Engine")          # Engine13 / Engine12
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
