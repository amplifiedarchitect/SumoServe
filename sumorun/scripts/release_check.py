#!/usr/bin/env python3
# Copyright Efficiency Solutions LLC. Licensed under the PolyForm Shield License 1.0.0 (see LICENSE.md).
"""Is this SumoServe setup shippable? Its setup downloads the engine this PC's card needs from EngineUrl
(sumo-setup.iss; the site forwards /sumo/serve/download/ to the release "engines" of the SumoComponents repository,
site.json components_github_repo and serve_engine_tag: SumoServe's own releases hold only the setup).
A setup whose engine archives are not online fails on every PC that lacks them. This
checks each archive the built setup names (build/installer/engines.iss) at that address, following the redirect, by
its size; it prints the release's files when one is missing. Exit 0 = shippable.

    python3 sumorun/scripts/release_check.py [--url https://amplifiedarchitect.com/sumo/serve/download/]
"""
import argparse
import re
import sys
import urllib.error
import urllib.request
from pathlib import Path

REPO = Path(__file__).resolve().parents[2]
OUT = REPO / "build" / "installer"
ISS = REPO / "sumorun" / "installer" / "sumo-setup.iss"


def defines(text: str) -> dict:
    return dict(re.findall(r'#define\s+(\w+)\s+"([^"]*)"', text))


def online_size(url: str) -> int | None:
    """The file's size at url (redirects followed), or None when it is not there."""
    req = urllib.request.Request(url, headers={"Range": "bytes=0-0", "User-Agent": "SumoServe-release-check"})
    try:
        with urllib.request.urlopen(req, timeout=30) as r:
            rng = r.headers.get("Content-Range", "")
            if "/" in rng:
                return int(rng.rsplit("/", 1)[1])
            return int(r.headers.get("Content-Length") or 0) or None
    except (urllib.error.URLError, OSError, ValueError):
        return None


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--url", default=defines(ISS.read_text(encoding="utf-8-sig")).get("EngineUrl"))
    a = ap.parse_args()
    eng = defines((OUT / "engines.iss").read_text())
    archives = [(eng[f"Engine{n}Name"], int(eng[f"Engine{n}Packed"])) for n in ("13", "12")]
    bad = []
    for name, size in archives:
        got = online_size(a.url + name)
        ok = got == size
        print(f"{'ok  ' if ok else 'MISSING'} {a.url}{name}" + ("" if ok else f" ({'not found' if got is None else f'{got} bytes, expected {size}'})"))
        if not ok:
            bad.append(name)
    if bad:
        setup = sorted(OUT.glob("SumoServe-Setup-*.exe"))
        print("\nNot shippable: publish them (sumorun/scripts/release_publish.py does both releases):")
        print("  SumoComponents, release 'engines':", *[str(OUT / n) for n, _ in archives], sep="\n    ")
        print("  SumoServe, release v<version> (the setup alone):", *[str(p) for p in setup], sep="\n    ")
        return 1
    print("shippable: every engine the setup downloads is online")
    return 0


if __name__ == "__main__":
    sys.exit(main())
