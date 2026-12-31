# Copyright Efficiency Solutions LLC. Licensed under the PolyForm Shield License 1.0.0 (see ../../LICENSE.md).
"""The release's file list (people who know will want to see what the big downloads hold before they
run them). Writes build/installer/SumoServe-<version>-files.md, the text of the release notes:

    what is new in this version (its section of sumorun/WHATS_NEW.md)
    the setup, each engine archive, the .dmg for the Mac and the archive for Linux: size and SHA-256
    every file inside each archive: size, SHA-256, and where it comes from
        NVIDIA's libraries: the version and NVIDIA's own download of it; the CUDA 12 ones are compared byte for byte
        with NVIDIA's archives, the CUDA 13 ones with the CUDA toolkit they were copied from
        Intel's libraries: Intel's compiler, whose files they are, unchanged
        SumoServe's own programs: built from this repository's engine/ folder (engine_build.bat), with the build time

Run after engine_pack.py and build.cmd:  python3 sumorun/scripts/release_files.py [--commit SHA]
The commit named is the one the app was staged from (stage.py writes it into build/dist/manifest.json), or --commit.
Each engine program names the commit it was built from when its build folder's SOURCE-COMMIT.txt (engine_build.bat)
belongs to that very file; an older build gives its date and engine/'s last change.
Reads build/installer/ (the release folder), NVIDIA's CUDA 12 archives (SUMORUN_CUDA12_DL, default
D:\\sumo-serve-tools\\cuda12-dl) and the CUDA 13 toolkit (SUMORUN_CUDA_BIN, as stage.py); downloads nothing (one HEAD
request per CUDA 13 library checks NVIDIA's link). Needs 7z.
"""
import argparse
import hashlib
import json
import os
import re
import subprocess
import sys
import urllib.request
import zipfile
from pathlib import Path

REPO = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(Path(__file__).resolve().parent))
import stage  # noqa: E402  (where each engine program is built: the same paths stage.py copies from)
from release_systems import INSTALLER as OUT, packages  # noqa: E402
CUDA12_DL = Path(os.environ.get("SUMORUN_CUDA12_DL") or REPO.parent / "sumo-serve-tools/cuda12-dl")
CUDA13_BIN = Path(os.environ.get("SUMORUN_CUDA_BIN") or REPO.parent / "sumo-serve-tools/cuda13/bin/x64")
NV_REDIST = "https://developer.download.nvidia.com/compute/cuda/redist/"
CHUNK = 1 << 20
WHAT = {
    "sumoserve-engine.exe": "SumoServe's engine for Qwen4 models",
    "sumoserve-engine-fn.exe": "SumoServe's engine for Qwen3.8-Flash-Next",
    "sumoserve-engine-inkling.exe": "SumoServe's engine for Inkling-2-Mini",
    "sumoserve-engine-nemochonk.exe": "SumoServe's engine for NemoChonk-Nano-95B-A7B",
    "sumoserve-engine-glimmer.exe": "SumoServe's engine for Muse Glimmer 1.5 30B",
    "cublas64_12.dll": "NVIDIA cuBLAS", "cublasLt64_12.dll": "NVIDIA cuBLASLt", "cudart64_12.dll": "NVIDIA CUDA runtime",
    "cublas64_13.dll": "NVIDIA cuBLAS", "cublasLt64_13.dll": "NVIDIA cuBLASLt",
}
ARCHIVE_FOR = {"cuda13": "NVIDIA cards from the RTX 20 and GTX 16 series on (CUDA 13)",
               "cuda12": "older NVIDIA cards: GTX 10 series and Volta (CUDA 12)",
               "intel": "Intel Arc B-series cards (beta)", "amd": "AMD Radeon RX 6000, 7000 and 9000 cards (beta)"}


INSTALL = {
    "windows": "**Windows:** run `{}`. It installs SumoServe and downloads the one engine archive your graphics card needs; it checks "
               "that archive's SHA-256 (written into the setup) and stops if it does not match.",
    "mac": "**Mac with an Apple chip, beta (macOS 15 or newer, 16 GB of memory or more):** open `{}` and drag SumoServe to Applications. It is signed by Efficiency "
           "Solutions LLC and checked by Apple.",
    "linux": """**Linux (Ubuntu 22.04, Debian 12, or newer):**

  ```sh
  curl -fsSL https://amplifiedarchitect.com/sumo/linux/sumo-archive-keyring.gpg | sudo tee /usr/share/keyrings/sumo-archive-keyring.gpg > /dev/null
  sudo curl -fsSL -o /etc/apt/sources.list.d/sumo.sources https://amplifiedarchitect.com/sumo/linux/sumo.sources
  sudo apt update && sudo apt install sumoserve
  ```

  Then open SumoServe from the menu, or run `sumoserve`. On a server without a desktop, run it as a service:

  ```sh
  systemctl --user enable --now sumoserve && sudo loginctl enable-linger $USER
  ```

  Updates come through apt. Or download `{0}` below and run `sudo apt install ./{0}`: it adds the same updates.""",
}


def hash_stream(stream) -> tuple[str, int]:
    h, n = hashlib.sha256(), 0
    for block in iter(lambda: stream.read(CHUNK), b""):
        h.update(block)
        n += len(block)
    return h.hexdigest(), n


def sha256_file(p: Path) -> str:
    with p.open("rb") as f:
        return hash_stream(f)[0]


def archive_files(archive: Path) -> list[dict]:
    out = subprocess.run(["7z", "l", "-slt", "-ba", str(archive)], capture_output=True, text=True, check=True).stdout
    files = []
    for rec in out.split("\n\n"):
        f = dict(line.split(" = ", 1) for line in rec.splitlines() if " = " in line)
        if f.get("Path") and not f.get("Attributes", "").startswith("D"):
            files.append({"name": f["Path"], "built": f.get("Modified", "")[:10]})
    for f in files:
        p = subprocess.Popen(["7z", "x", "-so", str(archive), f["name"]], stdout=subprocess.PIPE,
                             stderr=subprocess.DEVNULL)
        f["sha256"], f["bytes"] = hash_stream(p.stdout)
        if p.wait() != 0:
            sys.exit(f"7z could not read {f['name']} from {archive.name}")
    return sorted(files, key=lambda f: f["name"])


def nvidia_matches() -> dict:
    """sha256 of each DLL in NVIDIA's CUDA 12 archives -> (version, archive name, its URL) (redistrib_*.json gives
    the URL; the version is in the archive's name)."""
    urls = {}
    for j in CUDA12_DL.glob("redistrib_*.json"):
        for comp in json.loads(j.read_text()).values():
            if isinstance(comp, dict) and isinstance(comp.get("windows-x86_64"), dict):
                rel = comp["windows-x86_64"]["relative_path"]
                urls[Path(rel).name] = NV_REDIST + rel
    found = {}
    for z in CUDA12_DL.glob("*.zip"):
        with zipfile.ZipFile(z) as zf:
            for info in zf.infolist():
                if info.filename.lower().endswith(".dll") and "/bin/" in info.filename:
                    with zf.open(info) as f:
                        ver = re.search(r"-(\d+(?:\.\d+)+)-archive", z.name)
                        found[hash_stream(f)[0]] = (ver and ver.group(1), z.name, urls.get(z.name), "archive")
    return found


def cuda13_matches() -> dict:
    """sha256 of each cuBLAS DLL in the CUDA 13 toolkit -> (version, NVIDIA's archive name, its URL if it answers).
    The version is the toolkit's own (include/cublas_api.h)."""
    head = (CUDA13_BIN.parents[1] / "include" / "cublas_api.h").read_text(errors="replace")
    ver = ".".join(re.search(rf"#define CUBLAS_VER_{k}\s+(\d+)", head).group(1) for k in ("MAJOR", "MINOR", "PATCH", "BUILD"))
    name = f"libcublas-windows-x86_64-{ver}-archive.zip"
    url = f"{NV_REDIST}libcublas/windows-x86_64/{name}"
    try:
        urllib.request.urlopen(urllib.request.Request(url, method="HEAD"), timeout=20).close()
    except OSError:
        url = None
    return {sha256_file(p): (ver, name, url, "toolkit") for p in CUDA13_BIN.glob("cublas*64_13.dll")}


# archive (cuda13 / cuda12 / intel / amd) -> file in it -> the build that made it (stage.py's sources)
BUILT_FROM = {"cuda13": {"sumoserve-engine.exe": stage.ENGINE, "sumoserve-engine-fn.exe": stage.ENGINE_FN,
                         "sumoserve-engine-inkling.exe": stage.ENGINE_INK, "sumoserve-engine-nemochonk.exe": stage.ENGINE_NC,
                         "sumoserve-engine-glimmer.exe": stage.ENGINE_GL},
              "cuda12": {"sumoserve-engine.exe": stage.ENGINE12, "sumoserve-engine-inkling.exe": stage.ENGINE12_INK,
                         "sumoserve-engine-glimmer.exe": stage.ENGINE12_GL},
              "intel": {"sumoserve-engine.exe": stage.ENGINE_INTEL},
              "amd": {"sumoserve-engine.exe": stage.ENGINE_AMD, "sumoserve-device.exe": stage.DEVICE_AMD}}
FOLDER = {"intel": "engine-intel", "amd": "engine-amd"}               # an engine whose source is not in engine/


def built_commit(tag: str, f: dict) -> str | None:
    """The commit in SOURCE-COMMIT.txt of the build folder that made this file, if that folder's program is still
    this very file (same SHA-256) and the stamp was written after it."""
    exe = BUILT_FROM.get(tag, {}).get(f["name"])
    if exe is None or not exe.is_file():
        return None
    stamp = stage.BUILD / exe.relative_to(stage.BUILD).parts[0] / "SOURCE-COMMIT.txt"
    if not stamp.is_file() or stamp.stat().st_mtime < exe.stat().st_mtime or sha256_file(exe) != f["sha256"]:
        return None
    return stamp.read_text().strip() or None


def gb(n: int) -> str:
    return f"{n / 1e9:.2f} GB" if n >= 1e8 else f"{n / 1e6:.1f} MB"


def git(*args) -> str:
    return subprocess.run(["git", "-C", str(REPO), *args], capture_output=True, text=True).stdout.strip()


def whats_new(version: str) -> str:
    text = (REPO / "sumorun" / "WHATS_NEW.md").read_text(encoding="utf-8")
    part = re.search(rf"^## {re.escape(version)}\n(.+?)(?=^## |\Z)", text, re.S | re.M)
    return part.group(1).strip() if part else sys.exit(f"sumorun/WHATS_NEW.md has no section {version}")


# engines that are projects of their own: their source folders, and their tests
ALONE = {"nemochonk": (["engine/src/nemochonk", "engine/include/sumoserve/nemochonk"], ["engine/tests/nemochonk"]),
         "glimmer": (["engine/src/glimmer"], ["engine/tests/glimmer_*"])}
SCRIPT = "sumorun/scripts/engine_build.bat"


def same_source(a: str, b: str, program: str, folder: str = "engine") -> bool:
    """A program's own source differs between commits a and b in comment lines only, and the build script lost or changed
    no code line (new lines are another engine's build mode)."""
    own = [folder] if folder != "engine" else next((src for name, (src, _) in ALONE.items() if name in program), None) or \
        ["engine", ":(exclude,glob)engine/tests/**", *(f":(exclude,glob){p}{'' if '*' in p else '/**'}" for src, tests in ALONE.values() for p in (*src, *tests))]
    for paths, signs in ((own, ("+", "-")), ([SCRIPT], ("-",))):
        for line in git("diff", "-U0", a, b, "--", *paths).splitlines():
            body = line[1:].strip()
            if line.startswith(signs) and not line.startswith(("+++", "---")) and body and \
                    not body.startswith(("//", "#", "rem ", ";", "echo usage")):
                return False
    return True


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--commit", help="the commit the setup was made from (default: build/dist/manifest.json's)")
    ap.add_argument("--public", metavar="SHA", help="the public repository's commit exported from this one "
                    "(export-public-serve.sh): the notes name it in place of this repository's commits")
    ap.add_argument("--public-of", action="append", default=[], metavar="COMMIT=SHA",
                    help="the public commit that holds the engines' source as in COMMIT: names the source of an engine older than this release")
    args = ap.parse_args()
    public_of = dict(pair.split("=", 1) for pair in args.public_of)
    iss = (OUT / "engines.iss").read_text()
    names = dict(re.findall(r'#define Engine(\w+)Name "([^"]+)"', iss))
    setups = sorted(OUT.glob("SumoServe-Setup-*.exe"))
    if len(setups) != 1 or not names:
        sys.exit(f"{OUT} must hold one SumoServe-Setup-*.exe and engines.iss")
    setup = setups[0]
    version = setup.stem.split("-")[-1]
    nv = nvidia_matches() | cuda13_matches()
    try:
        staged = json.loads((stage.BUILD / "dist" / "manifest.json").read_text())
    except (OSError, ValueError):
        staged = {}
    commit = args.commit or staged.get("commit")
    if not commit:
        sys.exit("no commit: build/dist/manifest.json has none (staged before 12-20); give --commit")
    if not args.commit and staged.get("uncommitted"):
        sys.exit(f"the app was staged with {staged['uncommitted']} uncommitted changes: commit, stage again, or give --commit")
    commit = git("rev-parse", "--short=9", commit) or sys.exit(f"no commit {commit} in this repository")
    downloads = packages(version)
    for system, p in downloads.items():
        made = p.with_name(p.name + ".json")             # what the build staged, beside its package
        if system != "windows" and git("rev-parse", "--short=9", json.loads(made.read_text())["commit"]) != commit:
            sys.exit(f"{p.name} was made from another commit than the setup ({commit})")
    eng = git("log", "-1", "--format=%h (%ad)", "--date=short", "--", "engine")
    shown = commit
    if args.public:
        if not re.fullmatch(r"[0-9a-f]{40}", args.public):
            sys.exit("--public takes the full 40-character commit")
        shown = eng = args.public[:9]
    lines = [f"# What's new in SumoServe {version}", "", whats_new(version), "", "# What is in this release", "",
             "To install, download only the file for your computer:", "",
             *(f"- {INSTALL[system].format(p.name)}" for system, p in downloads.items()), "",
             "Models are downloaded later, from Hugging Face, each file checked against its SHA-256.", "",
             f"Made from commit `{shown}` of this repository. The source of everything below is in it, except NVIDIA's, "
             "Intel's and AMD's libraries, which are their own files, unchanged.", "",
             "## Release files", "", "| File | Size | SHA-256 | Description |", "|---|---|---|---|",
             *(f"| `{p.name}` | {gb(p.stat().st_size)} | `{sha256_file(p)}` | SumoServe for {system.capitalize()} |"
               for system, p in downloads.items())]
    archives = []
    for key in sorted(names, key=lambda k: (k.isdigit(), k), reverse=True):
        a = OUT / names[key]
        tag = f"cuda{key}" if key.isdigit() else key.lower()
        archives.append((tag, a))
        lines.append(f"| `{a.name}` | {gb(a.stat().st_size)} | `{sha256_file(a)}` | the engine for "
                     f"{ARCHIVE_FOR[tag]}; the setup downloads it |")
    for tag, a in archives:
        folder = FOLDER.get(tag, "engine")
        lines += ["", f"## Inside `{a.name}`", "", "| File | Size | SHA-256 | Where it comes from |", "|---|---|---|---|"]
        kernels = [f for f in archive_files(a) if "/" in f["name"] and not f["name"].endswith(".dll")]      # AMD's: too many to name each
        if kernels:
            lines.append(f"| `rocm/`: {len(kernels)} kernel files | {gb(sum(f['bytes'] for f in kernels))} | | AMD's files, unchanged, from AMD's ROCm {stage.rocm_version()}: "
                         "rocBLAS's and hipBLASLt's code for these cards |")
        for f in archive_files(a):
            if f in kernels:
                continue
            what = WHAT.get(f["name"], "")
            if f["name"].lower().startswith(("cublas", "cudart")):
                hit = nv.get(f["sha256"])
                if not hit:
                    sys.exit(f"{f['name']} in {a.name} matches none of NVIDIA's files here: not listed as NVIDIA's")
                ver, zname, url, kind = hit
                link = f"[`{zname}`]({url})" if url else f"`{zname}`"
                src = (f"{what} {ver}, NVIDIA's file, unchanged: the same bytes as in NVIDIA's {link}" if kind == "archive"
                       else f"{what} {ver}, NVIDIA's file, copied unchanged from NVIDIA's CUDA toolkit; NVIDIA's own "
                            f"download of this version: {link}")
            elif tag == "intel" and f["name"] not in BUILT_FROM[tag]:
                src = f"Intel's file, unchanged, from Intel's oneAPI DPC++ compiler {stage.oneapi_version()}"
            elif tag == "amd" and f["name"] not in BUILT_FROM[tag]:
                theirs = re.match(r"(msvcp|vcruntime)", Path(f["name"]).name)
                src = "Microsoft's C++ runtime, unchanged" if theirs else f"AMD's file, unchanged, from AMD's ROCm {stage.rocm_version()}"
            else:
                made = built_commit(tag, f)
                if made and args.public:
                    if same_source(made, commit, f["name"], folder):
                        made = args.public
                    elif not (made := next((sha for c, sha in public_of.items() if same_source(made, c, f["name"], folder)), None)):
                        sys.exit(f"the source of {f['name']} changed in code since it was built, and the source it was built from is not public")
                src = (f"{what}, built from commit `{made[:9]}` of this repository (`{folder}/`, `sumorun/scripts/engine_build.bat`)"
                       if made else
                       f"{what}, built {f['built']} from this repository's `{folder}/` folder (`sumorun/scripts/engine_build.bat`)")
            lines.append(f"| `{f['name']}` | {gb(f['bytes'])} | `{f['sha256']}` | {src} |")
    lines += ["", f"`engine/` last changed in commit {eng}. NVIDIA's libraries are covered by NVIDIA's CUDA license, "
              "installed with SumoServe in `licenses\\` (`NVIDIA-CUDA-EULA.txt`, `NVIDIA-CUDA12-EULA.txt`), Intel's by Intel's licenses (`notices\\intel-oneapi`), AMD's by theirs (`notices\\amd-rocm`). SumoServe's own parts: PolyForm Shield 1.0.0; "
              "The open-source code it is built on: MIT (see `notices/ENGINE-MIT.txt`).", ""]
    dest = OUT / f"SumoServe-{version}-files.md"
    dest.write_text("\n".join(lines))
    print("wrote", dest)


if __name__ == "__main__":
    main()
