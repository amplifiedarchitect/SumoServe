#!/usr/bin/env python3
"""Build the Windows Intel Arc (SYCL) package of the q4_lite engine WITH the .sumoserve port: component sumoserve-q4-lite, two programs.  Local only: nothing is uploaded.

    python tools/packaging/build_sycl_port_windows.py --oneapi C:/oneapi --vcvars "C:/.../VC/Auxiliary/Build/vcvars64.bat" --out out-port-sycl-win [--serves]
    python tools/packaging/build_sycl_port_windows.py ... --sumoserve-exe C:/b/sumoserve.exe --port-exe C:/b/sumoserve-q4-lite.exe --out ...      # package executables that are already built

The package is `sumoserve-q4-lite-<version>-windows-x86_64-sycl-port` (the folder `<version>-windows-x86_64-sycl-port` that package_engine.py makes with `--variant port`),
with its own engine-component.json (id sumoserve-q4-lite, shape q4_lite, variant port), and it carries BOTH programs of the shape, as the CUDA package of the shape does
(build_cuda_windows.py, SHAPE=q4_lite):
  sumoserve.exe           the GGUF engine at the q4_lite geometry (engine/sycl, SHAPE=q4_lite): the entrypoint, runs the UD GGUF builds exactly as build_sycl_windows.py's package
  sumoserve-q4-lite.exe   the standalone host of the owner's .sumoserve tiers: the Intel Arc port, engine/src/q4lite/sycl/port (Compact / Balanced / Ultra)
so installing it never takes the UD builds away (it is a superset of the package build_sycl_windows.py makes with SHAPE=q4_lite).
  sumoserve-vision.exe    the CPU picture reader (vision_cpu.py: SumoServe's own reader, MSVC, portable, no GPU runtime), so the main `sumoserve` route of a Qwen4 tier reads pictures on Intel Arc;
                       package_engine.py then writes the capability word `sumoserve_vision` into the manifest.  --no-reader makes the package of 0.1.79 / 0.1.80 (no reader, no word); --reader-exe packages a built one.

features: package_engine.py writes `sumoserve_on_main` into every q4_lite package of cuda / hip / sycl (this one too: its `sumoserve.exe` is the q4_lite engine with the Q4S route compiled in,
and the Control's default main route on Intel needs the word).  The manifest gets `"features": ["sumoserve_on_main", "sumoserve_tiers"]` (sumoserve_tiers ONLY when --serves is given), and --serves is only accepted when `sumoserve-q4-lite.exe --features` really names
sumoserve_tiers (the port that serves prints it).  Without --serves no "features" key is written, and a port that already names sumoserve_tiers is refused (a build that serves must be
packaged as serving).  The Control reads that word from the manifest (terminal/sumoserve_control/qwen4_family.engine_declares), never by starting the engine.  Today's port has
no --features (no --serve either), so the package it makes carries no features and the Control offers no Intel .sumoserve tier.

Without --sumoserve-exe / --port-exe it builds them (icx 2026.x under the Visual Studio environment of --vcvars, AOT for --aot, default bmg-g31 = Arc Pro B70; the port with
-DQ4LITE_SYCL=ON -DQ4LITE_SYCL_TARGETS=intel_gpu_<aot>, at most --jobs compile jobs, default 4: the AOT device code is memory hungry).  The packager then stages both programs, the
Unified Runtime adapters (ur_*.dll, umf*.dll: loaded by name at run time), lets package_engine.py bundle everything either program imports, and checks the result with
package_engine.py --verify and binary_deps.py.  `--smoke` runs both programs with PATH=System32 and an empty ONEAPI_ROOT (--version of the port, --help of sumoserve.exe).
"""

from __future__ import annotations

import argparse
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

REPO = Path(__file__).resolve().parents[2]
PACK = REPO / "tools" / "packaging"
sys.path.insert(0, str(PACK))
import vision_cpu  # noqa: E402  (the CPU picture reader of the package)
FEATURE = "sumoserve_tiers"
READER_FEATURE = "sumoserve_vision"   # package_engine.py writes it when the package holds sumoserve-vision.exe: the main route reads pictures (qwen4_family.ENGINE_CAPABILITY_FLAGS["main_pictures"])
MIN_RUNTIME_AOT = "0.1.78"       # the first Control that judges a Windows SYCL row by the card (feed.SYCL_WINDOWS_ARCH_GATED_FROM)
SHAPE = "q4_lite"


def engine_version() -> str:
    text = (REPO / "engine" / "CMakeLists.txt").read_text(encoding="utf-8", errors="replace")
    m = re.search(r"^\s*project\s*\([^)]*VERSION\s+([0-9][0-9.]*)", text, re.M)
    if not m:
        raise SystemExit("build_sycl_port_windows.py: no project VERSION in engine/CMakeLists.txt")
    return m.group(1)


def keep_symbols() -> bool:
    """The release keeps a PDB per exe (owner decision 2026-11-25, as build_sycl_windows.py); SUMOSERVE_KEEP_SYMBOLS=0 builds without (a test build)."""
    return os.environ.get("SUMOSERVE_KEEP_SYMBOLS", "1") != "0"


def symbols_dir(ver: str, variant: str = "port") -> Path:
    """Where the symbol files of this package go: ${SYMBOLS_DIR:-<repo>/symbols}/<package name>/ (never inside the package)."""
    suffix = f"-{variant}" if variant else ""
    return Path(os.environ.get("SYMBOLS_DIR") or REPO / "symbols") / f"sumoserve-q4-lite-{ver}-windows-x86_64-sycl{suffix}"


def port_sycl_targets(aot: str) -> str:
    """Map --aot device tokens (e.g. 'bmg-g31', 'bmg-g21,bmg-g31', 'bmg-g31,spir64') to -DQ4LITE_SYCL_TARGETS=..."""
    targets = []
    for tok in [x.strip() for x in aot.replace(";", ",").split(",") if x.strip()]:
        targets.append("spir64" if tok == "spir64" else ("intel_gpu_" + tok.replace("-", "_")))
    return ",".join(targets) or "intel_gpu_bmg_g31"


def env_line(vcvars: str, setvars: str, cmd: list[str]) -> str:
    line = 'call "{}" >nul && call "{}" --force >nul && '.format(vcvars.replace("/", "\\"), setvars.replace("/", "\\"))
    return line + subprocess.list2cmdline(cmd)


def run(cmd: list[str], vcvars: str, setvars: str, cwd: Path | None = None) -> None:
    line = env_line(vcvars, setvars, cmd)
    print("+", line, flush=True)
    subprocess.run('cmd /d /s /c "' + line + '"', check=True, cwd=cwd)


def probe(exe: Path, args: list[str], vcvars: str, setvars: str) -> tuple[int, list[str]]:
    """(exit code, stdout lines) of `exe args`, under the build's Visual Studio + oneAPI environment (the exe imports the oneAPI runtime)."""
    r = subprocess.run('cmd /d /s /c "' + env_line(vcvars, setvars, [str(exe), *args]) + '"', capture_output=True, text=True, errors="replace", timeout=300)
    return r.returncode, (r.stdout or "").splitlines()


def vc_redist_dirs(vcvars: str) -> list[str]:
    """.../VC/Redist/MSVC/<newest>/x64/Microsoft.VC14x.CRT of the Visual Studio of `vcvars` (msvcp140, vcruntime140, vcruntime140_1)."""
    vc = Path(vcvars).resolve().parents[2]
    found = sorted((vc / "Redist" / "MSVC").glob("*/x64/Microsoft.VC*.CRT"))
    return [str(found[-1])] if found else []


def features_of(port: Path, vcvars: str, setvars: str) -> list[str]:
    """The words `sumoserve-q4-lite.exe --features` prints (every whitespace / comma separated token of its stdout); [] when the port has no --features (today's CLI exits 1 on it)."""
    code, lines = probe(port, ["--features"], vcvars, setvars)
    if code != 0:
        return []
    return [w for line in lines for w in re.split(r"[\s,\[\]\"']+", line) if w]


def smoke(folder: Path, ver: str) -> int:
    """Both programs with a minimal PATH (System32 only) and ONEAPI_ROOT empty: every DLL must come from the package (or the OS / driver)."""
    env = {"SystemRoot": os.environ.get("SystemRoot", r"C:\Windows"), "PATH": os.environ.get("SystemRoot", r"C:\Windows") + r"\System32", "ONEAPI_ROOT": ""}
    bad = 0
    r = subprocess.run([str(folder / "sumoserve-q4-lite.exe"), "--version"], capture_output=True, text=True, timeout=120, env=env, cwd=str(folder))
    said = (r.stdout or r.stderr).strip().splitlines()[:1]
    print("smoke: sumoserve-q4-lite.exe --version with PATH=System32 and ONEAPI_ROOT empty ->", r.returncode, said, flush=True)
    bad += 0 if r.returncode == 0 and said == ["sumoserve-q4-lite " + ver] else 1
    r = subprocess.run([str(folder / "sumoserve.exe"), "--help"], capture_output=True, text=True, timeout=120, env=env, cwd=str(folder))
    first = (r.stdout or r.stderr).strip().splitlines()[:1]
    print("smoke: sumoserve.exe --help with PATH=System32 and ONEAPI_ROOT empty ->", r.returncode, first, flush=True)
    bad += 0 if first and "sumoserve generate" in first[0] else 1
    if (folder / "sumoserve-vision.exe").is_file():
        r = subprocess.run([str(folder / "sumoserve-vision.exe"), "--version"], capture_output=True, text=True, timeout=120, env=env, cwd=str(folder))
        said = (r.stdout or r.stderr).strip().splitlines()[:1]
        print("smoke: sumoserve-vision.exe --version with PATH=System32 and ONEAPI_ROOT empty ->", r.returncode, said, flush=True)
        bad += 0 if r.returncode == 0 and said == ["sumoserve-vision"] else 1
    return bad


def main(argv=None) -> int:
    # RETIRED (owner decision 2026-12-14, one engine, release 0.2.32): a SYCL package holds `sumoserve` alone (SHAPE=q4_lite build_sycl_windows.py); this script builds the sumoserve-q4-lite port that package_engine.py
    # now refuses in a sycl package (Q4LITE_PACKAGE_BACKENDS), so it stops unless Q4LITE_SYCL_PORT_LAB=1 (a lab build that is never packaged).
    if os.environ.get("Q4LITE_SYCL_PORT_LAB") != "1":
        print("build_sycl_port_windows.py: retired: SYCL packages carry no sumoserve-q4-lite; use SHAPE=q4_lite build_sycl_windows.py", file=sys.stderr)
        return 2
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--oneapi", required=True, help="the Intel oneAPI folder (setvars.bat, compiler/latest/bin; DPC++ icx 2026.x)")
    ap.add_argument("--vcvars", required=True, help="vcvars64.bat of Visual Studio")
    ap.add_argument("--aot", default="bmg-g31", help="the AOT device list of the GPU code, e.g. bmg-g31 (Arc Pro B70); the Windows package has no SPIR-V fallback")
    ap.add_argument("--sumoserve-exe", type=Path, default=None, help="package this sumoserve.exe (the q4_lite-shape engine of build_sycl_windows.py, SHAPE=q4_lite) instead of building it")
    ap.add_argument("--port-exe", type=Path, default=None, help="package this sumoserve-q4-lite.exe (the SYCL port) instead of building it")
    ap.add_argument("--build-dir", type=Path, default=None, help="folder for the build trees (b-sumoserve, b-port) of what is built here")
    ap.add_argument("--out", type=Path, default=None)
    ap.add_argument("--jobs", type=int, default=4, help="compile jobs of the port (and of sumoserve.exe when it is built here)")
    ap.add_argument("--python", default=sys.executable)
    ap.add_argument("--variant", default="port", help="the variant tag of the folder name (default port: <version>-windows-x86_64-sycl-port)")
    ap.add_argument("--pdb-dir", type=Path, default=None, help="optional directory containing sumoserve.pdb and sumoserve-q4-lite.pdb when packaging prebuilt binaries (default: beside each exe); SUMOSERVE_KEEP_SYMBOLS=0 skips symbol archival")
    ap.add_argument("--reader-exe", type=Path, default=None, help="package this sumoserve-vision.exe (the CPU picture reader, vision_cpu.py) instead of building it")
    ap.add_argument("--no-reader", action="store_true", help="a package without the picture reader (the 0.1.79 / 0.1.80 shape): the main route then reads no pictures on Intel Arc")
    ap.add_argument("--serves", action="store_true", help='write "features": ["sumoserve_tiers"] into the manifest: only for a port that serves (its --features must name sumoserve_tiers)')
    ap.add_argument("--smoke", action="store_true", help="after packaging, run the minimal-PATH checks of both programs")
    a = ap.parse_args(argv)

    ver = engine_version()
    setvars = str(Path(a.oneapi) / "setvars.bat")
    if not Path(setvars).is_file():
        ap.error(f"no setvars.bat in {a.oneapi}")
    out = a.out or REPO / "out-port-sycl-win"
    build = a.build_dir or REPO / "engine" / "build-sycl-port-win"
    sdev = port_sycl_targets(a.aot)
    symbols = keep_symbols()
    sym_flags = ["-DSUMOSERVE_KEEP_SYMBOLS=ON"] if symbols else []

    sumoserve_exe, port_exe = a.sumoserve_exe, a.port_exe
    if sumoserve_exe is None:
        sb = build / "b-sumoserve"
        cfg = ["-DCMAKE_BUILD_TYPE=Release", "-DCMAKE_C_COMPILER=icx", "-DCMAKE_CXX_COMPILER=icx", "-DSUMOSERVE_SYCL_PARITY=OFF", f"-DSUMOSERVE_SYCL_AOT={a.aot}", "-DSUMOSERVE_GEOMETRY=" + SHAPE, *sym_flags]
        if not (REPO / "engine" / "include" / "sumoserve" / "core" / "geometries" / (SHAPE + ".hpp")).is_file():
            print(f"build_sycl_port_windows.py: no engine/include/sumoserve/core/geometries/{SHAPE}.hpp", file=sys.stderr)
            return 1
        run(["cmake", "-G", "Ninja", "-S", str(REPO / "engine" / "sycl"), "-B", str(sb), *cfg], a.vcvars, setvars)
        run(["cmake", "--build", str(sb), "--target", "sumoserve", "--", "-j", str(a.jobs)], a.vcvars, setvars)
        sumoserve_exe = sb / "sumoserve.exe"
    if port_exe is None:
        pb = build / "b-port"
        run(["cmake", "-S", str(REPO / "engine" / "src" / "q4lite" / "sycl" / "port"), "-B", str(pb), "-G", "Ninja", "-DCMAKE_BUILD_TYPE=Release",
             "-DCMAKE_C_COMPILER=icx", "-DCMAKE_CXX_COMPILER=icx", "-DQ4LITE_SYCL=ON", "-DQ4LITE_VENDORED_ZSTD=ON", f"-DQ4LITE_SYCL_TARGETS={sdev}", *sym_flags], a.vcvars, setvars)
        run(["cmake", "--build", str(pb), "--target", "sumoserve-q4-lite", "--", "-j", str(a.jobs), "-k", "0"], a.vcvars, setvars)
        port_exe = pb / "sumoserve-q4-lite.exe"
    reader_exe = None
    if not a.no_reader:
        reader_exe = a.reader_exe or vision_cpu.build(build / "b-vision", vcvars=a.vcvars, jobs=a.jobs, symbols=symbols)
    for exe in (sumoserve_exe, port_exe, *([reader_exe] if reader_exe else [])):
        if not Path(exe).is_file():
            print(f"build_sycl_port_windows.py: {exe} does not exist", file=sys.stderr)
            return 1

    # the programs say what they are
    code, lines = probe(Path(sumoserve_exe), ["--geometry"], a.vcvars, setvars)
    if not lines or lines[0].strip() != SHAPE:
        print(f"build_sycl_port_windows.py: sumoserve.exe --geometry says {lines[:1]}, not {SHAPE!r}", file=sys.stderr)
        return 1
    print(f"sumoserve.exe is built for {SHAPE} (--geometry)", flush=True)
    code, lines = probe(Path(port_exe), ["--version"], a.vcvars, setvars)
    said = lines[0].strip() if lines else ""
    if code != 0 or said != "sumoserve-q4-lite " + ver:
        print(f"build_sycl_port_windows.py: sumoserve-q4-lite.exe --version says {said!r}, not {'sumoserve-q4-lite ' + ver!r}", file=sys.stderr)
        return 1
    print(f"sumoserve-q4-lite.exe: {said}", flush=True)

    # features: the flag and the program must agree
    words = features_of(Path(port_exe), a.vcvars, setvars)
    declares = FEATURE in words
    if a.serves and not declares:
        print(f"build_sycl_port_windows.py: --serves, but sumoserve-q4-lite.exe --features does not name {FEATURE} (words: {words}): this port does not serve", file=sys.stderr)
        return 1
    if declares and not a.serves:
        print(f"build_sycl_port_windows.py: sumoserve-q4-lite.exe --features names {FEATURE}: package it with --serves", file=sys.stderr)
        return 1
    print(f"features: {'[' + FEATURE + ']' if a.serves else 'none (the port does not serve)'}", flush=True)

    if symbols:
        sym = symbols_dir(ver, a.variant)
        sym_cmd = [a.python, str(PACK / "keep_symbols.py"), "pe", "--out", str(sym), "--require"]
        if a.pdb_dir is not None:
            sym_cmd += ["--pdb-dir", str(a.pdb_dir)]
        sym_cmd += [str(sumoserve_exe), str(port_exe), *([str(reader_exe)] if reader_exe else [])]
        subprocess.run(sym_cmd, check=True)
        print("symbols:", sym, flush=True)

    stage = Path(tempfile.mkdtemp(prefix="sumoserve-sycl-port-stage-"))
    try:
        shutil.copy2(sumoserve_exe, stage / "sumoserve.exe")
        shutil.copy2(port_exe, stage / "sumoserve-q4-lite.exe")
        if reader_exe is not None:
            shutil.copy2(reader_exe, stage / "sumoserve-vision.exe")
        (stage / "BUILD.json").write_text(
            '{"version": "%s", "source": "tools/packaging/build_sycl_port_windows.py", "backend": "sycl", "sycl": "oneAPI DPC++ (AOT %s)", "portable": false, "port": true, "serves": %s%s}\n'
            % (ver, a.aot, "true" if a.serves else "false", ', "vision": "cpu", "vision_cpu": "sumoserve-vision"' if reader_exe is not None else ""), encoding="utf-8")
        (stage / "licenses").mkdir()
        lic = REPO / "LICENSE"
        if lic.is_file():
            shutil.copy2(lic, stage / "licenses" / "LICENSE-sumoserve.txt")
        sbin = Path(a.oneapi) / "compiler" / "latest" / "bin"
        # the Unified Runtime loads its Level Zero adapter by name at run time (not an import of the exe): copy it, and the memory-framework pieces it needs
        for pattern in ("ur_*.dll", "umf*.dll"):
            for dll in sorted(sbin.glob(pattern)):
                if dll.stem.lower().endswith("d"):          # the debug builds need the debug C runtime: never shipped
                    continue
                shutil.copy2(dll, stage / dll.name)
        search = ["--search", str(sbin), "--search", str(Path(a.oneapi) / "tcm" / "latest" / "bin")]
        for d in vc_redist_dirs(a.vcvars):
            search += ["--search", d]
        archs = [x.strip() for x in a.aot.replace(";", ",").split(",") if x.strip()]
        arch_args = [item for x in archs for item in ("--arch", x)]
        if "spir64" not in archs:           # pure AOT, no SPIR-V fallback: only a Control that knows the card rule (0.1.78) may install it (the row in the feed carries the same min_runtime), as build_sycl_port_linux.sh does
            arch_args += ["--min-runtime", MIN_RUNTIME_AOT]
        out.mkdir(parents=True, exist_ok=True)
        cmd = [a.python, str(PACK / "package_engine.py"), "--src", str(stage), "--backend", "sycl", "--version", ver, "--out", str(out), *arch_args,
               "--platform", "windows-x86_64", "--build-id", f"release-{ver}-sycl-win-port", "--entrypoint", "sumoserve.exe", "--shape", SHAPE, "--variant", a.variant,
               "--include", "licenses/*", "--include", "sumoserve-q4-lite.exe", *(["--include", "sumoserve-vision.exe"] if reader_exe is not None else []), *search]
        print("+", subprocess.list2cmdline(cmd), flush=True)
        subprocess.run(cmd, check=True)
    finally:
        shutil.rmtree(stage, ignore_errors=True)

    folder = out / (f"{ver}-windows-x86_64-sycl" + (f"-{a.variant}" if a.variant else ""))
    if not folder.is_dir():
        print(f"build_sycl_port_windows.py: {folder} was not made", file=sys.stderr)
        return 1
    manifest = folder / "engine-component.json"
    data = json.loads(manifest.read_text(encoding="utf-8"))
    if a.serves:
        data["features"] = sorted(set(data.get("features") or []) | {FEATURE})       # package_engine.py already wrote sumoserve_on_main (the q4_lite `sumoserve` runs the .sumoserve tiers on the main route): keep it
        manifest.write_text(json.dumps(data, indent=1) + "\n", encoding="utf-8")      # same writing as package_engine.py; the files list is untouched
    elif set(data.get("features") or []) - {"sumoserve_on_main", READER_FEATURE}:
        print("build_sycl_port_windows.py: the manifest has a features key without --serves", file=sys.stderr)
        return 1
    if (READER_FEATURE in (data.get("features") or [])) != (reader_exe is not None):
        print(f"build_sycl_port_windows.py: the manifest {'names' if READER_FEATURE in (data.get('features') or []) else 'does not name'} {READER_FEATURE}, but the package {'has no' if reader_exe is None else 'holds a'} picture reader", file=sys.stderr)
        return 1
    for tool in ("package_engine.py --verify", "binary_deps.py"):
        name, _, flag = tool.partition(" ")
        subprocess.run([a.python, str(PACK / name), *([flag] if flag else []), str(folder)], check=True)
    if a.smoke and smoke(folder, ver) != 0:
        return 1
    print(f"package: {folder}  features={data.get('features', [])}")
    print("built:", out)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
