#!/usr/bin/env python3
"""Assemble Windows' installable folder `build/dist/SumoServe/` from what the builds made (macOS and Linux: stage_posix.py,
which uses this file's parts).

    build/runtime/python.exe sumorun/scripts/stage.py       (from the repo root; about 25 s)
    python3 sumorun/scripts/stage.py                        (the same in WSL, several minutes: 2 GB through its D: mount)

Layout (sumorun/app/sumorun/paths.py reads the same):
    SumoServe.exe                 the launcher (build/launcher)
    runtime/                     Python 3.12 (build/runtime, slimmed); python.exe copied as sumoserve-server.exe
    app/                         the host: sumorun_main.py + the sumorun package
    server/                      the server tree, a mirror of terminal/: what serve/server.py, the setup's three
                                 tools and qwen4_family import (followed through the code), all of serve/ but its
                                 tests, and data/
    engine/                      sumoserve.exe as sumoserve-engine.exe (Qwen4), engine-fn's as sumoserve-engine-fn.exe
                                 (Qwen3.8-Flash-Next), sumoserve-vision.exe as sumoserve-vision.exe, and the
                                 CUDA libraries the engine imports (read from its import table)
    engine-cuda12/               the engine for older cards (GTX 10 series, Volta: build/engine-cuda12, CUDA 12.9) as
                                 sumoserve-engine.exe and its CUDA 12 libraries; the app runs it when no card is RTX 20
                                 or newer (hardware.engine_for)
    engine-intel/                the engine for Intel Arc B-series cards (build/engine-intel) as sumoserve-engine.exe, and
                                 Intel's runtime libraries
    engine-amd/                  the engine for AMD Radeon RX 6000, 7000 and 9000 cards (build/engine-amd) as
                                 sumoserve-engine.exe, sumoserve-device.exe, and AMD's runtime libraries and kernels in rocm/
    assets/                      icon, tray picture, page marks
    licenses/                    our license, the engine's MIT license and its parts' notices, NVIDIA's, Python's, each
                                 Python package's

Also writes build/dist/manifest.json (every file, size, SHA-256) for the release scan.
"""
from __future__ import annotations

import ast
import hashlib
import json
import os
import re
import shutil
import struct
import subprocess
import sys
import tempfile
from pathlib import Path

REPO = Path(__file__).resolve().parents[2]
TERM = REPO / "terminal"
BUILD = REPO / "build"
DIST_ROOT = BUILD / "dist"
DIST = DIST_ROOT / "SumoServe"
ASSET_BUILD = REPO / "sumorun" / "assets" / "build"


def _cuda_bin() -> Path:
    for p in (os.environ.get("SUMORUN_CUDA_BIN"), REPO.parent / "sumo-serve-tools/cuda13/bin/x64", r"D:\sumo-serve-tools\cuda13\bin\x64"):
        if p and Path(p).is_dir():
            return Path(p)
    sys.exit("stage: CUDA bin folder not found (set SUMORUN_CUDA_BIN)")


def _cuda12_bin() -> Path:
    for p in (os.environ.get("SUMORUN_CUDA12_BIN"), REPO.parent / "sumo-serve-tools/cuda12/bin", r"D:\sumo-serve-tools\cuda12\bin"):
        if p and Path(p).is_dir():
            return Path(p)
    sys.exit("stage: CUDA 12 bin folder not found (set SUMORUN_CUDA12_BIN)")


def _oneapi() -> Path:
    for p in (os.environ.get("SUMORUN_ONEAPI"), REPO.parent / "sumo-serve-tools/oneapi", r"D:\sumo-serve-tools\oneapi"):
        if p and Path(p).is_dir():
            return Path(p)
    sys.exit("stage: Intel's compiler folder not found (set SUMORUN_ONEAPI)")


def oneapi_version() -> str:
    """The version of Intel's compiler, as its own package names it."""
    return next((_oneapi() / "conda-meta").glob("dpcpp-cpp-rt-*.json")).name.split("-")[3]


def _rocm() -> Path:
    for p in (os.environ.get("SUMORUN_ROCM"), REPO.parent / "sumo-serve-tools/rocm-win", r"D:\sumo-serve-tools\rocm-win"):
        if p and Path(p).is_dir():
            return Path(p) / "Lib" / "site-packages"
    sys.exit("stage: AMD's compiler folder not found (set SUMORUN_ROCM)")


def rocm_version() -> str:
    """The version of AMD's ROCm, as its own package names it."""
    return next(_rocm().glob("rocm_sdk_core-*.dist-info")).name.split("-")[1].removesuffix(".dist")


LAUNCHER = BUILD / "launcher" / "SumoServe.exe"
RUNTIME = BUILD / "runtime"
ENGINE = BUILD / "engine" / "sumoserve.exe"
ENGINE12 = BUILD / "engine-cuda12" / "sumoserve.exe"
ENGINE_INTEL = BUILD / "engine-intel" / "sumoserve.exe"
ENGINE_AMD = BUILD / "engine-amd" / "sumoserve.exe"
DEVICE_AMD = BUILD / "engine-amd" / "sumoserve-device.exe"      # lists the AMD cards as the engine numbers them
AMD_CARDS = ("gfx1200", "gfx1201", "gfx1100", "gfx1101", "gfx1102", "gfx1030", "gfx1031", "gfx1032")      # engine_build.bat's
ENGINE_FN = BUILD / "engine-fn" / "sumoserve.exe"      # Qwen3.8-Flash-Next's engine (its own compiled model shape)
# Inkling-2-Mini's own program, from the Flash-Next trees (engine_build.bat build fn / build fn12)
ENGINE_INK = BUILD / "engine-fn" / "src" / "inkling2" / "sumoserve-inkling.exe"
ENGINE12_INK = BUILD / "engine-fn-cuda12" / "src" / "inkling2" / "sumoserve-inkling.exe"
# NemoChonk-Nano-95B-A7B's own program (engine_build.bat build nc; CUDA 13 only)
ENGINE_NC = BUILD / "engine-nc" / "sumoserve-engine-nemochonk.exe"
# Muse Glimmer 1.5 30B's own program (engine_build.bat build gl; CUDA 13 only)
ENGINE_GL = BUILD / "engine-gl" / "sumoserve-engine-glimmer.exe"
ENGINE12_GL = BUILD / "engine-gl-cuda12" / "sumoserve-engine-glimmer.exe"
VISION = BUILD / "vision" / "bin" / "sumoserve-vision.exe"

# the server's entry files; everything they import comes with them
SERVER_ROOTS = ["serve/server.py", "serve/sumorun_routes.py", "sumoserve_control/qwen4_family.py",
                "tools/qwen4_split_gguf.py", "tools/iq_pack.py", "tools/qwen4_mtp_rt.py",
                "sumoserve_control/inkling_family.py", "tools/inkling_tokenizer.py",
                "sumoserve_control/nemochonk_family.py", "tools/nemochonk_tokenizer.py",
                "sumoserve_control/glimmer_family.py", "sumoserve_control/glimmer_fit.py",
                *(f"families/{f.name}" for f in sorted((TERM / "families").glob("*.py")))]
RUNTIME_DROP_DIRS = {"Scripts", "include", "libs"}                     # at the runtime's top
STDLIB_DROP = {"ensurepip", "lib2to3", "idlelib", "tkinter", "turtledemo", "test", "unittest/test"}
SITE_DROP = re.compile(r"^(pip|pip-.*\.dist-info|setuptools.*|_distutils_hack|distutils-precedence\.pth|wheel.*)$")
SKIP_NAMES = {"__pycache__", ".pytest_cache", ".mypy_cache", ".ruff_cache"}


def fail(msg: str) -> None:
    sys.exit(f"stage: {msg}")


def copytree(src: Path, dst: Path, skip=lambda p: False) -> None:
    for root, dirs, files in os.walk(src):
        r = Path(root)
        dirs[:] = [d for d in dirs if d not in SKIP_NAMES and not skip(r / d)]
        for f in files:
            s = r / f
            if skip(s) or f.endswith((".pyc", ".pyo")):
                continue
            d = dst / s.relative_to(src)
            d.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(s, d)


# ---------- the server's import closure ----------

def _module_files(base: Path, dotted: str) -> list[Path]:
    """The files that importing `dotted` from sys.path entry `base` runs (package __init__s included)."""
    parts = dotted.split(".") if dotted else []
    out = []
    for i in range(1, len(parts) + 1):
        pkg = base.joinpath(*parts[:i])
        if (pkg / "__init__.py").is_file():
            out.append(pkg / "__init__.py")
    if parts:
        f = base.joinpath(*parts[:-1], parts[-1] + ".py")
        if f.is_file():
            out.append(f)
    return out


TOOL_STR = [re.compile(r"""["']tools/(\w+\.py)["']"""), re.compile(r""""tools"\s*/\s*"(\w+\.py)\"""")]


def server_closure() -> set[Path]:
    seen: set[Path] = set()
    todo = [TERM / r for r in SERVER_ROOTS]
    for t in todo:
        if not t.is_file():
            fail(f"missing server file {t}")
    while todo:
        f = todo.pop()
        if f in seen:
            continue
        seen.add(f)
        src = f.read_text(encoding="utf-8", errors="replace")
        try:
            tree = ast.parse(src, filename=str(f))
        except SyntaxError as e:
            fail(f"cannot parse {f}: {e}")
        # a script run directly has its own folder on sys.path; the server tree root is always on it
        bases = [TERM, f.parent]
        found: list[Path] = []
        for node in ast.walk(tree):
            if isinstance(node, ast.Import):
                for a in node.names:
                    for b in bases:
                        found += _module_files(b, a.name)
            elif isinstance(node, ast.ImportFrom):
                if node.level:
                    base = f.parent
                    for _ in range(node.level - 1):
                        base = base.parent
                    mod = node.module or ""
                    found += _module_files(base, mod)
                    for a in node.names:                       # from . import x  -> x may be a module
                        found += _module_files(base, ".".join(p for p in (mod, a.name) if p))
                else:
                    for b in bases:
                        found += _module_files(b, node.module)
                        for a in node.names:
                            found += _module_files(b, f"{node.module}.{a.name}")
            elif (isinstance(node, ast.Call) and getattr(node.func, "attr", getattr(node.func, "id", "")) == "import_module"
                  and node.args and isinstance(node.args[0], ast.Constant) and isinstance(node.args[0].value, str)):
                for b in bases:
                    found += _module_files(b, node.args[0].value)
        for rx in TOOL_STR:                                    # tools the code starts as programs
            for name in rx.findall(src):
                p = TERM / "tools" / name
                if p.is_file():
                    found.append(p)
        todo += [p for p in found if p not in seen]
    return seen


def stage_server(dst: Path) -> int:
    files = server_closure()
    serve = TERM / "serve"
    for p in serve.rglob("*"):                                 # all of serve/ but its tests
        rel = p.relative_to(serve)
        if p.is_dir() or any(x in SKIP_NAMES for x in rel.parts):
            continue
        if rel.parts[0] == "fixtures" or p.name.startswith("test_") or p.name in {"conftest.py", "mcp_fake_server.py"}:
            continue
        if p.suffix in (".pyc", ".pyo"):
            continue
        files.add(p)
    for p in (TERM / "data").rglob("*"):
        if p.is_file() and not any(x in SKIP_NAMES for x in p.parts):
            files.add(p)
    for p in sorted(files):
        if p.name.startswith("test_") and p.parent.name != "serve":
            continue
        d = dst / p.relative_to(TERM)
        d.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(p, d)
    return len(files)


# ---------- the engine and its libraries ----------

def pe_imports(path: Path) -> list[str]:
    """DLL names in a PE file's import table (normal imports)."""
    b = path.read_bytes()
    pe = struct.unpack_from("<I", b, 0x3C)[0]
    if b[pe:pe + 4] != b"PE\0\0":
        fail(f"{path} is not a PE file")
    nsec = struct.unpack_from("<H", b, pe + 6)[0]
    optsz = struct.unpack_from("<H", b, pe + 20)[0]
    opt = pe + 24
    magic = struct.unpack_from("<H", b, opt)[0]
    dd = opt + (112 if magic == 0x20B else 96)
    imp_rva = struct.unpack_from("<I", b, dd + 8)[0]
    secs = []
    for i in range(nsec):
        s = opt + optsz + 40 * i
        vsize, va, rawsize, rawptr = struct.unpack_from("<IIII", b, s + 8)
        secs.append((va, max(vsize, rawsize), rawptr))

    def off(rva: int) -> int:
        for va, size, raw in secs:
            if va <= rva < va + size:
                return rva - va + raw
        fail(f"{path}: rva {rva:#x} outside sections")

    names = []
    if imp_rva:
        o = off(imp_rva)
        while True:
            name_rva = struct.unpack_from("<I", b, o + 12)[0]
            if not name_rva:
                break
            n = off(name_rva)
            names.append(b[n:b.index(b"\0", n)].decode("ascii"))
            o += 20
    return names


def _copy_imports(exes: list[Path], cuda: Path, dst: Path) -> list[str]:
    """The libraries of the maker's folder the programs import (followed through the libraries' own imports), copied into dst.
    Windows' own and the graphics driver's stay the PC's."""
    have = {p.name.lower(): p for p in cuda.iterdir() if not p.name.lower().startswith(("api-ms-", "ucrtbase", "ze_"))}
    want, todo = [], list(exes)
    while todo:
        for name in pe_imports(todo.pop()):
            p = have.get(name.lower())
            if p and p.name not in want:
                want.append(p.name)
                todo.append(p)
    for n in want:
        shutil.copy2(cuda / n, dst / n)
    return want


def stage_engine(dst: Path) -> list[str]:
    for src, how in ((ENGINE, "build / vision"), (VISION, "build / vision"), (ENGINE_FN, "configure fn, then build fn"),
                     (ENGINE_INK, "configure fn, then build fn"), (ENGINE_NC, "build nc"), (ENGINE_GL, "build gl")):
        if not src.is_file():
            fail(f"missing {src} (run sumorun/scripts/engine_build.bat {how})")
    dst.mkdir(parents=True, exist_ok=True)
    shutil.copy2(ENGINE, dst / "sumoserve-engine.exe")
    shutil.copy2(ENGINE_FN, dst / "sumoserve-engine-fn.exe")      # same CUDA 13 libraries as the Qwen4 engine
    shutil.copy2(ENGINE_INK, dst / "sumoserve-engine-inkling.exe")       # Inkling-2-Mini's own program
    shutil.copy2(ENGINE_NC, dst / "sumoserve-engine-nemochonk.exe")      # NemoChonk-Nano-95B-A7B's own program
    shutil.copy2(ENGINE_GL, dst / "sumoserve-engine-glimmer.exe")        # Muse Glimmer 1.5 30B's own program
    shutil.copy2(VISION, dst / "sumoserve-vision.exe")
    return _copy_imports([ENGINE, ENGINE_FN, ENGINE_INK, ENGINE_NC, ENGINE_GL, VISION], _cuda_bin(), dst)


def stage_engine12(dst: Path) -> list[str]:
    """The engine for older cards; the picture reader is engine/'s (it runs on the CPU)."""
    if not ENGINE12.is_file():
        fail(f"missing {ENGINE12} (run sumorun/scripts/engine_build.bat configure cuda12, then build cuda12)")
    for exe, how in ((ENGINE12_INK, "build fn12"), (ENGINE12_GL, "build gl12")):
        if not exe.is_file():
            fail(f"missing {exe} (run sumorun/scripts/engine_build.bat {how})")
    dst.mkdir(parents=True, exist_ok=True)
    shutil.copy2(ENGINE12, dst / "sumoserve-engine.exe")
    shutil.copy2(ENGINE12_INK, dst / "sumoserve-engine-inkling.exe")
    shutil.copy2(ENGINE12_GL, dst / "sumoserve-engine-glimmer.exe")
    return _copy_imports([ENGINE12, ENGINE12_INK, ENGINE12_GL], _cuda12_bin(), dst)


def stage_engine_intel(dst: Path) -> list[str]:
    """The engine for Intel cards. Its graphics adapters are loaded by name, so no import table lists them."""
    if not ENGINE_INTEL.is_file():
        fail(f"missing {ENGINE_INTEL} (run sumorun/scripts/engine_build.bat build intel)")
    dst.mkdir(parents=True, exist_ok=True)
    shutil.copy2(ENGINE_INTEL, dst / "sumoserve-engine.exe")
    lib = _oneapi() / "Library" / "bin"
    adapters = [p for pattern in ("ur_adapter_level_zero*.dll", "ur_win_proxy_loader.dll", "umf*.dll") for p in sorted(lib.glob(pattern))
                if not p.stem.endswith("d")]          # no debug builds
    for p in adapters:
        shutil.copy2(p, dst / p.name)
    return sorted({*(p.name for p in adapters), *_copy_imports([ENGINE_INTEL, *adapters], lib, dst)})


def _msvc() -> Path:
    """Microsoft's C++ runtime, of the compiler the engines are built with."""
    found = sorted(Path(r"C:\Program Files (x86)\Microsoft Visual Studio\18\BuildTools\VC\Redist\MSVC").glob(r"14.44.*\x64\Microsoft.VC143.CRT"))
    return found[-1] if found else fail("missing Microsoft's C++ runtime (Visual Studio's build tools)")


def stage_engine_amd(dst: Path) -> list[str]:
    """The engine for AMD cards. rocBLAS and hipBLASLt find their kernels from their own folder (rocm\\bin), so they stay together;
    the HIP runtime is beside the programs too: Windows looks there before System32, where AMD's driver has another one."""
    for p in (ENGINE_AMD, DEVICE_AMD):
        if not p.is_file():
            fail(f"missing {p} (run sumorun/scripts/engine_build.bat build amd)")
    sys.path.insert(0, str(REPO / "terminal" / "tools" / "hip"))
    from dll_closure import dll_closure, pe_imports as every_import      # delayed imports too
    core, libs = _rocm() / "_rocm_sdk_core", _rocm() / "_rocm_sdk_libraries"
    lib = dst / "rocm" / "bin"
    lib.mkdir(parents=True, exist_ok=True)
    shutil.copy2(ENGINE_AMD, dst / "sumoserve-engine.exe")
    shutil.copy2(DEVICE_AMD, dst / DEVICE_AMD.name)
    have = {p.name.lower(): p for d in (_msvc(), libs / "bin", core / "bin") for p in d.glob("*.dll")}
    comgr = have["amd_comgr.dll"]                     # the HIP runtime loads it by name
    want, todo = {comgr.name: comgr}, [ENGINE_AMD, DEVICE_AMD, comgr]
    while todo:
        for name in every_import(todo.pop()):
            p = have.get(name.lower())
            if p and p.name not in want:
                want[p.name] = p
                todo.append(p)
    for name, p in want.items():
        shutil.copy2(p, lib / name)
    for name in dll_closure(lib, [n for n in want if n.lower().startswith(("amdhip64", "amd_comgr", "msvcp", "vcruntime"))]):
        shutil.copy2(lib / name, dst / name)

    def other_card(p: Path) -> bool:
        card = re.search(r"gfx[0-9a-f]+", p.name)
        return bool(card) and card[0] not in AMD_CARDS
    for part in ("rocblas", "hipblaslt"):
        copytree(libs / "bin" / part / "library", lib / part / "library", other_card)
    header = _rocm() / "_rocm_sdk_devel" / "include" / "hipblaslt" / "hipblaslt-version.h"
    v = [int(re.search(rf"VERSION_{x}\s+(\d+)", header.read_text())[1]) for x in ("MAJOR", "MINOR", "PATCH")]
    (dst / "tuning").mkdir(exist_ok=True)
    for card in AMD_CARDS:                            # the fastest kernels measured on a card, for this hipBLASLt alone
        table = REPO / "terminal" / "tools" / "hip" / f"{card}-hipblaslt-{v[0] * 100000 + v[1] * 100 + v[2]}.txt"
        if table.is_file():
            shutil.copy2(table, dst / "tuning" / table.name)
    shutil.copy2(REPO / "terminal" / "data" / "qwen4_strp_ranks.bin", dst / "qwen4_strp_ranks.bin")
    (dst / "rocm" / ".kpack").mkdir()
    for card in AMD_CARDS:
        shutil.copy2(libs / ".kpack" / f"blas_lib_{card}.kpack", dst / "rocm" / ".kpack" / f"blas_lib_{card}.kpack")
    return sorted(want)


# ---------- runtime, app, assets, licenses ----------

def stage_runtime(dst: Path) -> None:
    if not (RUNTIME / "python.exe").is_file():
        fail(f"missing {RUNTIME} (copy D:\\sumo-serve-tools\\python312 there and pip install pystray)")
    lib = RUNTIME / "Lib"
    site = lib / "site-packages"

    def skip(p: Path) -> bool:
        rel = p.relative_to(RUNTIME)
        if len(rel.parts) == 1 and rel.parts[0] in RUNTIME_DROP_DIRS:
            return True
        if rel.parts[0] == "Lib":
            sub = "/".join(rel.parts[1:])
            if sub in STDLIB_DROP:
                return True
            if p.parent == site and SITE_DROP.match(p.name):
                return True
        return False

    copytree(RUNTIME, dst, skip)
    shutil.copy2(RUNTIME / "python.exe", dst / "sumoserve-server.exe")
    for n in ("python.exe", "pythonw.exe"):          # the launcher embeds python312.dll; the server runs as sumoserve-server.exe
        (dst / n).unlink(missing_ok=True)


def stage_app(dst: Path) -> None:
    app = REPO / "sumorun" / "app"
    copytree(app / "sumorun", dst / "sumorun")
    shutil.copy2(app / "sumorun_main.py", dst / "sumorun_main.py")


def stage_assets(dst: Path, web: Path, icon: str = "sumo-run.ico") -> None:
    need = [icon, "sumo-run-tray.png", "sumorun-mark.png", "sumorun-icon.png"]
    dst.mkdir(parents=True, exist_ok=True)
    for n in need:
        p = ASSET_BUILD / n
        if not p.is_file():
            fail(f"missing {p} (run sumorun/assets/make_icons.py)")
        shutil.copy2(p, dst / n)
    for n in ("sumorun-mark.png", "sumorun-icon.png"):
        shutil.copy2(ASSET_BUILD / n, web / n)


LICENSE_FILE = re.compile(r"^(LICEN[CS]E|COPYING|NOTICE|AUTHORS)", re.I)


def stage_licenses(dst: Path, python: Path, site: Path) -> int:
    """Our license, the engine's and its parts', Python's (`python`) and each package's in `site`."""
    dst.mkdir(parents=True, exist_ok=True)
    own = REPO / "LICENSE.md"
    if not own.is_file():
        fail("missing LICENSE.md (SumoServe's license)")
    shutil.copy2(own, dst / "LICENSE.md")
    copytree(REPO / "notices", dst / "notices")
    for d in (*sorted((REPO / "engine" / "third_party").iterdir()), REPO / "engine-intel/sycl/include/dpct"):    # the engines' built-in parts
        for f in d.iterdir() if d.is_dir() else []:
            if f.is_file() and LICENSE_FILE.match(f.name):
                shutil.copy2(f, dst / "notices" / f"engine-{d.name}-{f.name}")
    shutil.copy2(python, dst / "PYTHON-LICENSE.txt")
    rows = []
    for info in sorted(site.glob("*.dist-info")):
        meta = (info / "METADATA").read_text(encoding="utf-8", errors="replace") if (info / "METADATA").is_file() else ""
        get = lambda k: next((ln.split(":", 1)[1].strip() for ln in meta.splitlines() if ln.startswith(k + ":")), "")
        name, ver = get("Name") or info.name, get("Version")
        lic = get("License-Expression") or get("License")
        if not lic or len(lic) > 80:
            lic = next((ln.split("::")[-1].strip() for ln in meta.splitlines() if ln.startswith("Classifier: License")), lic[:80])
        rows.append(f"{name} {ver}: {lic}")
        out = dst / "python-packages" / name
        for f in info.rglob("*"):
            if f.is_file() and (LICENSE_FILE.match(f.name) or "licenses" in f.relative_to(info).parts[:-1]):
                out.mkdir(parents=True, exist_ok=True)
                shutil.copy2(f, out / f.name)
    (dst / "python-packages" / "PACKAGES.txt").write_text("\n".join(rows) + "\n", encoding="utf-8")
    return len(rows)


def stage_cuda_licenses(dst: Path, cuda13: Path, cuda12: Path) -> None:
    """NVIDIA's CUDA EULAs: the cuBLAS beside each engine is in their Attachment A."""
    for folder, name in ((cuda13, "NVIDIA-CUDA-EULA.txt"), (cuda12, "NVIDIA-CUDA12-EULA.txt")):
        if not (folder / "LICENSE").is_file():
            fail(f"missing {folder / 'LICENSE'} (NVIDIA's license, shipped with its cuBLAS libraries)")
        shutil.copy2(folder / "LICENSE", dst / name)


def manifest(root: Path) -> dict:
    files, total = [], 0
    for p in sorted(root.rglob("*")):
        if p.is_file() and not p.is_symlink():
            h = hashlib.sha256()
            with p.open("rb") as fh:
                for chunk in iter(lambda: fh.read(1 << 20), b""):
                    h.update(chunk)
            n = p.stat().st_size
            total += n
            files.append({"path": p.relative_to(root).as_posix(), "size": n, "sha256": h.hexdigest()})
    return {"root": root.name, "files": len(files), "bytes": total, "list": files}


def git(*args: str) -> str:
    """git's answer; on Windows without git, WSL's."""
    if os.name == "nt" and not shutil.which("git"):
        cmd = ["wsl.exe", "git", "-C", f"/mnt/{REPO.drive[0].lower()}{REPO.as_posix()[2:]}"]
    else:
        cmd = ["git", "-C", str(REPO)]
    return subprocess.run([*cmd, *args], capture_output=True, text=True, check=True).stdout


def write_manifest(root: Path) -> dict:
    """build/dist/manifest.json: every file of the staged app and the commit it is from (release_files.py reads it)."""
    m = manifest(root)
    m["commit"] = git("rev-parse", "HEAD").strip()
    m["uncommitted"] = len(git("status", "--porcelain", "--untracked-files=no").splitlines())
    (root.parent / "manifest.json").write_text(json.dumps(m, indent=1), encoding="utf-8")
    return m


def installer_models(out: Path) -> int:
    """models.iss: the models of the setup's model page, from the app's own list, without what a feed added on this PC."""
    code = """
import json, sys
sys.path.insert(0, sys.argv[1])
from sumorun import models
print(json.dumps([{**{k: m[k] for k in ("id", "title", "build_title", "summary", "engine", "prepared_gb")},
                   "memory_gb": m.get("memory_gb"), "file": m["files"][0]["name"], "download_gb": models.download_gb(m)}
                  for m in models.CATALOG.values() if m["tested"] and not m.get("newer") and m.get("backends") != ["metal"]]))"""
    with tempfile.TemporaryDirectory() as empty:
        got = subprocess.run([sys.executable, "-c", code, str(REPO / "sumorun" / "app")], capture_output=True, text=True, check=True,
                             env={**os.environ, "SUMORUN_DATA_DIR": empty, "SUMORUN_APP_DIR": str(DIST)})
    rows = json.loads(got.stdout.splitlines()[-1])

    def text(s) -> str:
        return "'" + str(s).replace("'", "''") + "'"
    lines = ["{ written by sumorun/scripts/stage.py: the models of the model page }", "procedure AddModels();", "begin"]
    for i, m in enumerate(rows):
        title = f"{m['title']} {m['build_title']}, {m['download_gb']:g} GB" + (" (recommended)" if i == 0 else "")
        about = m["summary"] + (f" {m['memory_gb']} GB of memory, card and PC combined."
                                if m["memory_gb"] and "GB" not in m["summary"] else "")
        old, intel, amd = ((DIST / d / m["engine"]).is_file() for d in ("engine-cuda12", "engine-intel", "engine-amd"))
        lines.append(f"  AddModel({text(m['id'])}, {text(title)}, {text(about)}, {text(m['file'])}, "
                     f"{round(m['download_gb'] * 10)}, {round(m['prepared_gb'] * 10)}, {old}, {intel}, {amd});")
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text("\ufeff" + "\n".join([*lines, "end;"]) + "\n", encoding="utf-8")
    return len(rows)


def main() -> None:
    if not LAUNCHER.is_file():
        fail(f"missing {LAUNCHER} (run sumorun/launcher/build_launcher.bat)")
    if DIST.exists():
        shutil.rmtree(DIST)
    DIST.mkdir(parents=True)
    shutil.copy2(LAUNCHER, DIST / "SumoServe.exe")
    stage_runtime(DIST / "runtime")
    stage_app(DIST / "app")
    n_server = stage_server(DIST / "server")
    dlls = stage_engine(DIST / "engine")
    dlls12 = stage_engine12(DIST / "engine-cuda12")
    dlls_intel = stage_engine_intel(DIST / "engine-intel")
    dlls_amd = stage_engine_amd(DIST / "engine-amd")
    stage_assets(DIST / "assets", DIST / "server" / "serve" / "web")
    n_pkgs = stage_licenses(DIST / "licenses", DIST / "runtime" / "LICENSE.txt", DIST / "runtime" / "Lib" / "site-packages")
    stage_cuda_licenses(DIST / "licenses", _cuda_bin().parents[1], _cuda12_bin().parent)
    n_models = installer_models(DIST_ROOT.parent / "installer" / "models.iss")
    m = write_manifest(DIST)
    print(f"staged {DIST}: {m['files']} files, {m['bytes'] / 2**30:.2f} GiB; server files {n_server}; "
          f"engine libraries {', '.join(dlls)}; older-card engine libraries {', '.join(dlls12)}; Intel engine libraries {', '.join(dlls_intel)}; AMD engine libraries {', '.join(dlls_amd)}; python packages {n_pkgs}; models in the setup {n_models}")


if __name__ == "__main__":
    main()
