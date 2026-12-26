#!/usr/bin/env python3
"""Run the Mac engine's K/V cache kernels on a processor and check them against a reference (kv_cpu.cpp): no Mac needed.

    python3 engine/metal/tests/test_kv_cpu.py [--cxx g++]

Every case is its own program: the cache format, the model's query heads, and the element order of the matrix units.
"""
import argparse
import concurrent.futures
import itertools
import re
import subprocess
import sys
import tempfile
from pathlib import Path

METAL = Path(__file__).resolve().parents[1]
ENGINE = METAL.parent


def as_cpp(msl: str) -> str:
    """The few things a C++ compiler and msl_on_cpu.h cannot take as they are written (the selection of cells is not tested here)."""
    msl = re.sub(r"^kernel void (qsa_topk|qsa_score_mm)\(.*?^}$", "", msl, flags=re.M | re.S)
    msl = re.sub(r"^#include <.*$", "", msl, flags=re.M)
    msl = re.sub(r"^kernel void", "static void", msl, flags=re.M)
    msl = re.sub(r"^constant (\w+) (\w+) \[\[function_constant\((\d+)\)\]\];", r"constexpr \1 \2 = FUNCTION_CONSTANT_\3;", msl, flags=re.M)
    msl = re.sub(r"is_function_constant_defined\(\w+\)", "true", msl)
    msl = re.sub(r"^(\s+)threadgroup (\w+) (\w+\[)", r"\1static \2 \3", msl, flags=re.M)   # an array every thread of the group shares
    msl = re.sub(r"\b(\d+\.\d+)h\b", r"half(\1)", msl)
    return re.sub(r"\[\[.*?\]\]", "", msl)


def run(cxx: str, tmp: Path, turbo4: int, heads: int, k4: int) -> tuple[bool, str]:
    exe = tmp / f"kv_cpu_{turbo4}_{heads}_{k4}"
    include = (tmp, METAL / "tests", METAL / "include" / "metal_compat", ENGINE / "include")
    define = {"_XOPEN_SOURCE": 700, "_DARWIN_C_SOURCE": 1,   # (macOS: for ucontext.h)
              "KV_TURBO4": turbo4, "GEO_QH": heads, "KV_CPU_COOP_K4": k4,
              **{f"FUNCTION_CONSTANT_{i}": 0 for i in (3, 8, 24, 25, 30)}, "FUNCTION_CONSTANT_7": k4}
    build = [cxx, "-std=c++20", "-O2", "-w", *(f"-I{d}" for d in include), *(f"-D{k}={v}" for k, v in define.items()),
             str(METAL / "tests" / "kv_cpu.cpp"), "-o", str(exe)]
    for cmd in (build, [str(exe)]):
        r = subprocess.run(cmd, capture_output=True, text=True)
        if r.returncode:
            return False, r.stdout + r.stderr[:6000]
    return True, r.stdout


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--cxx", default="g++")
    cxx = ap.parse_args().cxx
    with tempfile.TemporaryDirectory() as d, concurrent.futures.ThreadPoolExecutor(4) as pool:
        tmp = Path(d)
        (tmp / "kernels.inc").write_text("".join(as_cpp((METAL / "kernels" / f).read_text()) for f in ("qsa.metal", "qsa_prompt.metal")))
        results = list(pool.map(lambda c: run(cxx, tmp, *c), itertools.product((0, 1), (24, 16), (0, 1))))
    for _, text in results:
        print(text, end="")
    return 0 if all(ok for ok, _ in results) else 1


if __name__ == "__main__":
    sys.exit(main())
