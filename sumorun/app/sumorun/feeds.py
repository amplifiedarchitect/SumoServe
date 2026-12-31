# Copyright Efficiency Solutions LLC. Licensed under the PolyForm Shield License 1.0.0 (see LICENSE.md).
"""The signed feeds on amplifiedarchitect.com: the newest SumoServe (appcast.xml), the models (models.json) and the
components (components.json), the first and the last one per system, each with a detached Ed25519 signature (<name>.sig) over its exact bytes.

refresh() reads the small .sig first: the same as the kept one = nothing changed, and nothing more is read. A new feed
is used only when its signature is right, it matches its schema exactly and its serial is not older than the newest one
read; otherwise the last good copy stays. A feed is data: it never carries code, commands or engine arguments.
"""
import json
import os
import sys
import xml.etree.ElementTree as ET

from . import download, paths, signing

BASE = "https://amplifiedarchitect.com/sumo/serve/update/"
_OF = {"windows": "", "mac": "-mac", "linux": "-linux"}


def names(system: str) -> dict:
    return {"app": f"appcast{_OF[system]}.xml", "models": "models.json", "components": f"components{_OF[system]}.json"}


NAMES = names({"darwin": "mac", "linux": "linux"}.get(sys.platform, "windows"))
MAX_FEED, MAX_SIG = 512 * 1024, 256
TIMEOUT = 20.0
SPARKLE, SUMO = "{http://www.andymatuschak.org/xml-namespaces/sparkle}", "{urn:sumo:update}"

_VERSION = r"^[0-9]{1,5}\.[0-9]{1,5}\.[0-9]{1,5}\Z"
_PART = r"^[0-9]{1,5}\.[0-9]{1,5}\.[0-9]{1,5}\.[0-9]{1,5}\Z"      # a component: its SumoServe's version and a number
_ID = r"^[a-z0-9][a-z0-9._-]{0,80}\Z"
_FILE = r"^[A-Za-z0-9][A-Za-z0-9._-]{0,150}\Z"
_KINDS = "cuda13|cuda12|metal"                                          # the engine builds (hardware.engine_for) an update names
_PARTS = _KINDS + "|sycl|hip"                                             # the first versions refuse a feed with another engine: an update's setup gets Intel's or AMD's
_WORDS = r"^[^\x00-\x1f\x7f]*\Z"


def _obj(required: dict, optional: dict | None = None) -> dict:
    return {"type": "object", "additionalProperties": False, "required": list(required),
            "properties": {**required, **(optional or {})}}


def _text(most: int = 300) -> dict:
    return {"type": "string", "minLength": 1, "maxLength": most, "pattern": _WORDS}


def _match(pattern: str) -> dict:
    return {"type": "string", "pattern": pattern}


def _list(items: dict, most: int, least: int = 0) -> dict:
    return {"type": "array", "items": items, "maxItems": most, "minItems": least}


_BYTES = {"type": "integer", "minimum": 1, "maximum": 1 << 40}
_SHA = _match(r"^[0-9a-f]{64}\Z")
_SERIAL = {"type": "integer", "minimum": 1, "maximum": 1 << 53}
_GB = {"type": ["number", "null"], "minimum": 0, "maximum": 10000}
_DATE = _match(r"^20[0-9]{2}-[01][0-9]-[0-3][0-9]\Z")
_DOWNLOAD = {"url": _text(500), "bytes": _BYTES, "sha256": _SHA}
_REPO, _REVISION = _match(r"^[A-Za-z0-9][\w.-]{0,95}/[A-Za-z0-9][\w.-]{0,95}\Z"), _match(r"^[0-9a-f]{40}\Z")
SCHEMAS = {
    "app": _obj({
        "serial": _SERIAL, "version": _match(_VERSION), "notes": _text(500),
        "setup": _obj({"name": _match(_FILE), "signature": _text(100), **_DOWNLOAD}),
        "engines": _list(_obj({"kind": _match(rf"^({_KINDS})\Z"), "name": _match(_FILE), **_DOWNLOAD}), 2)}),
    "models": _obj({
        "serial": _SERIAL,
        "models": _list(_obj({
            "id": _match(_ID), "family": _match(_ID), "title": _text(80), "build": _match(_FILE), "build_title": _text(80),
            "group": _text(40), "summary": _text(400), "license": _text(120), "page": _REPO, "published": _DATE,
            "needs_app": _match(_VERSION), "repo": _REPO, "revision": _REVISION,
            "prepared_gb": _GB, "fits_card_gib": _GB, "bits_per_weight": _GB, "card_gib": _GB, "memory_gb": _GB,
            "uncensored": {"type": "boolean"}, "known_issues": _list(_text(300), 10),
            "tested": _obj({"on": _DATE, "cards": _list(_text(60), 20, 1), "result": _text(300)}),
            "files": _list(_obj({"role": {"enum": ["shard1", "shard2", "draft", "mmproj", "tokenizer", "template"]},
                                 "name": _match(_FILE), "remote": _match(r"^[A-Za-z0-9][\w./-]{0,250}\Z"),
                                 "bytes": _BYTES, "sha256": _SHA, "repo": _REPO, "revision": _REVISION}), 8, 1),
        }), 200)}),
    "components": _obj({
        "serial": _SERIAL,
        "components": _list(_obj({
            "id": _match(rf"^(server|engine-[a-z0-9][a-z0-9._-]{{0,60}}-({_PARTS}))\Z"), "version": _match(_PART),
            "api": {"type": "integer", "minimum": 1, "maximum": 1000}, "name": _match(_FILE), **_DOWNLOAD,
        }), 50)}),
}


class FeedError(ValueError):
    pass


def version(v: str) -> tuple:
    return tuple(int(x) for x in v.split("."))


# ---------------------------------------------------------------- reading a signed feed's bytes
def _appcast(data: bytes) -> dict:
    channel = ET.fromstring(data).find("channel")
    items = channel.findall("item") if channel is not None else []
    if len(items) != 1:
        raise FeedError("not a single-item appcast")
    item = items[0]
    enc = item.findall("enclosure")
    if len(enc) != 1:
        raise FeedError("not a single setup")
    url = enc[0].get("url") or ""
    return {
        "serial": int(channel.findtext(SUMO + "serial") or 0), "version": item.findtext(SPARKLE + "version"),
        "notes": item.findtext(SPARKLE + "releaseNotesLink"),
        "setup": {"name": url.rsplit("/", 1)[-1], "url": url, "bytes": int(enc[0].get("length") or 0),
                  "sha256": enc[0].get(SUMO + "sha256"), "signature": enc[0].get(SPARKLE + "edSignature")},
        "engines": [{"kind": e.get("kind"), "name": (e.get("url") or "").rsplit("/", 1)[-1], "url": e.get("url"),
                     "bytes": int(e.get("length") or 0), "sha256": e.get("sha256")} for e in item.findall(SUMO + "engine")]}


def _links(name: str, doc: dict) -> list:
    if name == "app":
        return [doc["notes"], doc["setup"]["url"], *(e["url"] for e in doc["engines"])]
    return [c["url"] for c in doc.get("components", [])]


def read(name: str, data: bytes, sig: bytes) -> dict:
    """The feed's checked content. FeedError when its signature, its shape or an address in it is not right."""
    import jsonschema
    if len(data) > MAX_FEED:
        raise FeedError(f"larger than {MAX_FEED // 1024} KB")
    if not signing.verify(data, sig):
        raise FeedError("its signature is not SumoServe's")
    try:
        doc = _appcast(data) if name == "app" else json.loads(data.decode("utf-8"))
        jsonschema.Draft202012Validator(SCHEMAS[name]).validate(doc)
    except FeedError:
        raise
    except jsonschema.ValidationError as e:
        raise FeedError(f"wrong content at {'/'.join(map(str, e.absolute_path)) or 'the top'}") from None
    except (ValueError, TypeError, AttributeError, ET.ParseError) as e:
        raise FeedError(f"unreadable: {type(e).__name__}") from None
    for f in (f for m in doc.get("models", []) for f in m["files"]):
        if ".." in f["remote"].split("/"):
            raise FeedError("a file address that leaves its repository")
    ids = [m["id"] for m in doc.get("models", [])]
    if len(ids) != len(set(ids)):
        raise FeedError("a model listed twice")
    for u in _links(name, doc):
        if not download.allowed(u):
            raise FeedError("an address SumoServe does not download from")
    return doc


# ---------------------------------------------------------------- the kept copies
def _dir():
    return paths.DATA_DIR / "feeds"


def write(p, data: bytes) -> None:
    paths.put(p, data)


def _serials() -> dict:
    try:
        d = json.loads((_dir() / "serials.json").read_text(encoding="utf-8"))
        return {k: int(v) for k, v in d.items()} if isinstance(d, dict) else {}
    except (OSError, ValueError, TypeError):
        return {}


def kept(name: str) -> dict | None:
    """The last good copy on this PC, its signature checked again."""
    f = _dir() / NAMES[name]
    try:
        return read(name, f.read_bytes(), f.with_name(f.name + ".sig").read_bytes())
    except (OSError, FeedError):
        return None


# ---------------------------------------------------------------- the network
def base() -> str:
    """Our server; a test copy (SUMORUN_TEST) may name a local one. The keys are checked either way."""
    return (os.environ.get("SUMORUN_FEED_URL") if paths.TEST else None) or BASE


def _get(name: str, most: int) -> bytes:
    with download.open_url(base() + name, timeout=TIMEOUT) as r:
        data = r.read(most + 1)
    if len(data) > most:
        raise FeedError(f"larger than {most} bytes")
    return data


def refresh(name: str) -> dict | None:
    """A newer feed than the kept one, now kept; None when nothing changed. Raises FeedError or OSError."""
    file = _dir() / NAMES[name]
    sig_file = file.with_name(file.name + ".sig")
    sig = _get(NAMES[name] + ".sig", MAX_SIG)
    try:
        if sig.strip() == sig_file.read_bytes().strip() and kept(name) is not None:
            return None
    except OSError:
        pass
    data = _get(NAMES[name], MAX_FEED)
    doc = read(name, data, sig)
    seen = _serials()
    if doc["serial"] < seen.get(name, 0):
        raise FeedError(f"serial {doc['serial']} is older than {seen[name]}, already read")
    write(file, data)
    write(sig_file, sig)
    write(_dir() / "serials.json", json.dumps({**seen, name: doc["serial"]}).encode())
    return doc
