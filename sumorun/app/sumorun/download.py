# Copyright Efficiency Solutions LLC. Licensed under the PolyForm Shield License 1.0.0 (see LICENSE.md).
"""Resumable, hash-checked downloads (models, SumoServe's own updates), from the allowed hosts only.

A file downloads to <name>.part; a stopped download goes on from where it stopped (HTTP Range). The SHA-256 is read
over the whole file once it is complete; a mismatch deletes the .part and fails, so a damaged file is never used.
"""
import hashlib
import os
import time
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path

from . import __version__, paths

CHUNK = 8 << 20
UA = f"SumoServe/{__version__}"
# our server (feeds), GitHub and its release files, Hugging Face and its file servers; a leading dot = any subdomain
HOSTS = ("amplifiedarchitect.com", "github.com", "objects.githubusercontent.com", "release-assets.githubusercontent.com",
         "huggingface.co", ".huggingface.co", ".hf.co")


def allowed(url: str) -> bool:
    u = urllib.parse.urlsplit(url)
    host = (u.hostname or "").lower()
    if paths.TEST and u.scheme == "http" and host == "127.0.0.1":
        return True
    return u.scheme == "https" and u.port in (None, 443) and not u.username and \
        any(host == h or (h.startswith(".") and host.endswith(h)) for h in HOSTS)


class _Redirects(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        if not allowed(newurl):
            raise PermissionError(f"refused a redirect to {urllib.parse.urlsplit(newurl).hostname}")
        return super().redirect_request(req, fp, code, msg, headers, newurl)


_opener = urllib.request.build_opener(_Redirects)


def open_url(url: str, headers: dict | None = None, timeout: float = 60):
    if not allowed(url):
        raise PermissionError(f"{urllib.parse.urlsplit(url).hostname} is not a download address SumoServe uses")
    return _opener.open(urllib.request.Request(url, headers={"User-Agent": UA, **(headers or {})}), timeout=timeout)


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
    step = min(CHUNK, max(256 << 10, size // 100))         # a small file's progress moves too
    while have < size:
        try:
            with open_url(url, {"Range": f"bytes={have}-"} if have else None, timeout) as r:
                if have and r.status != 206:          # the server ignored the range: start over
                    have = 0
                    part.unlink(missing_ok=True)
                t0, got0 = time.time(), have
                with open(part, "ab" if have else "wb") as f:
                    while True:
                        if stop and stop():
                            raise InterruptedError("download stopped")
                        chunk = r.read(step)
                        if not chunk:
                            break
                        if stop and stop():       # asked while it waited: nothing is written after a stop
                            raise InterruptedError("download stopped")
                        f.write(chunk)
                        have += len(chunk)
                        if have > size:
                            break
                        if progress:
                            dt = max(time.time() - t0, 1e-6)
                            progress(have, size, (have - got0) / dt)
            tries = 0
        except (InterruptedError, PermissionError):
            raise
        except OSError as e:
            if stop and stop():
                raise InterruptedError("download stopped") from e
            tries += 1
            if tries > 8:
                raise OSError(f"the download of {dest.name} failed repeatedly: {e}") from e
            time.sleep(min(30, 2 ** tries))
            have = part.stat().st_size if part.exists() else 0
    if have != size:
        part.unlink(missing_ok=True)
        raise OSError(f"{dest.name}: {have} bytes received, {size} expected")
    got = sha256(part, checking)
    if got != digest:
        part.unlink(missing_ok=True)
        raise OSError(f"{dest.name} is damaged (SHA-256 {got[:12]}..., expected {digest[:12]}...): deleted, try again")
    os.replace(part, dest)
    return dest
