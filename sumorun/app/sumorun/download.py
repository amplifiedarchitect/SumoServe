# Copyright Efficiency Solutions LLC. Licensed under the PolyForm Shield License 1.0.0 (see LICENSE.md).
"""Resumable, hash-checked downloads (the model files). Runs only when the person chose "Download" in setup.

A file downloads to <name>.part; a stopped download goes on from where it stopped (HTTP Range). The SHA-256 is read
over the whole file once it is complete; a mismatch deletes the .part and fails, so a damaged file is never used.
"""
import hashlib
import os
import time
import urllib.request
from pathlib import Path

CHUNK = 8 << 20
UA = "SumoServe-setup"


def sha256(path: Path, progress=None) -> str:
    h = hashlib.sha256()
    done, total = 0, path.stat().st_size
    with open(path, "rb", buffering=0) as f:
        while chunk := f.read(64 << 20):
            h.update(chunk)
            done += len(chunk)
            if progress:
                progress(done, total)
    return h.hexdigest()


def fetch(url: str, dest: Path, size: int, digest: str, progress=None, stop=None, timeout: float = 60,
          checking=None) -> Path:
    """dest when complete and checked. progress(done_bytes, total_bytes, bytes_per_s); stop() -> True ends it
    (the .part stays for the next try). checking(done_bytes, total_bytes): the SHA-256 read after the last byte; it has
    its own count, so the download's progress never falls back to 0 while the file is checked."""
    dest = Path(dest)
    dest.parent.mkdir(parents=True, exist_ok=True)
    part = dest.with_name(dest.name + ".part")
    have = part.stat().st_size if part.exists() else 0
    if have > size:
        part.unlink()
        have = 0
    tries = 0
    while have < size:
        req = urllib.request.Request(url, headers={"User-Agent": UA, **({"Range": f"bytes={have}-"} if have else {})})
        try:
            with urllib.request.urlopen(req, timeout=timeout) as r:
                if have and r.status != 206:          # the server ignored the range: start over
                    have = 0
                    part.unlink(missing_ok=True)
                t0, got0 = time.time(), have
                with open(part, "ab" if have else "wb") as f:
                    while True:
                        if stop and stop():
                            raise InterruptedError("download stopped")
                        chunk = r.read(CHUNK)
                        if not chunk:
                            break
                        f.write(chunk)
                        have += len(chunk)
                        if progress:
                            dt = max(time.time() - t0, 1e-6)
                            progress(have, size, (have - got0) / dt)
            tries = 0
        except InterruptedError:
            raise
        except OSError as e:
            tries += 1
            if tries > 8:
                raise OSError(f"the download of {dest.name} failed repeatedly: {e}") from e
            time.sleep(min(30, 2 ** tries))
            have = part.stat().st_size if part.exists() else 0
    if have != size:
        raise OSError(f"{dest.name}: {have} bytes received, {size} expected")
    got = sha256(part, checking)
    if got != digest:
        part.unlink(missing_ok=True)
        raise OSError(f"{dest.name} is damaged (SHA-256 {got[:12]}..., expected {digest[:12]}...): deleted, try again")
    os.replace(part, dest)
    return dest
