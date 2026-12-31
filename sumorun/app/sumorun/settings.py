# Copyright Efficiency Solutions LLC. Licensed under the PolyForm Shield License 1.0.0 (see LICENSE.md).
"""SumoServe's settings: every option a person can tune, grouped, each with its help text (the page's ⓘ).

One file, DATA_DIR\\settings.json:  {"version": 1, "values": {key: value}, "setup": {...}}.
"values" holds only what the person changed; everything else is the default here. "setup" is what the installer and
the first start wrote (model and prepared-file folders, the hardware seen, whether setup finished).
A setting with "restart": True takes effect when the server restarts ("Save and restart server" on the page);
the rest apply at once.
"""
import json
import os
import sys
import shlex
from pathlib import Path

from . import DEFAULT_PORT, compression, paths, system

K = 1024
CONTEXT_CHOICES = [(32 * K, "32K"), (64 * K, "64K"), (128 * K, "128K"), (256 * K, "256K"), (512 * K, "512K"),
                   (1024 * K, "1M")]

GROUPS = [
    ("model", "Model", "Context, input and response behavior."),
    ("answers", "Answer defaults", "Used when an app sends no value of its own."),
    ("memory", "Memory and graphics card", "How SumoServe shares your computer's memory."),
    ("server", "Server", "Who can connect, and how many requests it takes."),
    ("app", "App", "How SumoServe starts and runs in the background."),
    ("extra", "Expert", "Arguments passed straight to the engine or the server."),
]

# key, group, label, kind, default, help, extra
#   kind: choice | int | number | bool | text | secret; card: only where the graphics card has its own memory
SCHEMA = [
    # ---------------------------------------------------------------- Model
    dict(key="context_length", group="model", label="Context length", kind="choice", default=256 * K,
         choices=CONTEXT_CHOICES, restart=True,
         help="How much text the model can process at once (your messages, its answers, attached files). "
              "A longer context takes more RAM: see Context compression for the cost at each length."),
    dict(key="compression", group="model", label="Context compression", kind="choice", default=compression.DEFAULT,
         choices=[(lv["id"], lv["label"]) for lv in compression.LEVELS], restart=True, help=compression.INFO),
    dict(key="vision", group="model", label="Read pictures", kind="bool", default=True, restart=True,
         help="Lets the model look at pictures you attach. The picture reader runs on the processor and takes "
              "extra RAM while the model is loaded."),
    dict(key="drafting", group="model", label="Drafting (faster writing)", kind="choice", default="mtp", restart=True,
         choices=[("mtp", "MTP (default)"), ("dflash2", "DFlash 2"), ("off", "Off")],
         help="A drafter predicts the next few words and the model verifies them, which speeds up responses. MTP is the "
              "model's own draft layer. DFlash 2, for Qwen4 on RTX cards, is faster for code and JSON and slightly slower "
              "for chat; it downloads once (0.79 GB). Off: less graphics memory, slower writing."),
    dict(key="mtp_spec", group="model", label="Draft words per check", kind="int", default=3, min=1, max=4,
         restart=True,
         help="For MTP: how many words it predicts before the model verifies them (1-4). Higher values can be faster "
              "when the predictions are accurate and slower when they are not."),
    dict(key="reasoning_budget_tokens", group="model", label="Thinking limit (tokens)", kind="int", default=0,
         min=0, restart=True,
         help="The most tokens the model may spend thinking before it answers. 0 = no limit."),
    # ---------------------------------------------------------------- Answers
    dict(key="temperature", group="answers", label="Temperature", kind="number", default=None, min=0, max=2,
         restart=True, placeholder="model default",
         help="Controls response variety. Lower values are more focused and repeatable, higher values more varied. "
              "Empty = the model's own default."),
    dict(key="top_p", group="answers", label="Top P", kind="number", default=None, min=0.01, max=1, restart=True,
         placeholder="model default",
         help="Picks only from the most likely words that together reach this share (0-1). Empty = the model's default."),
    dict(key="top_k", group="answers", label="Top K", kind="int", default=None, min=1, max=64, restart=True,
         placeholder="model default",
         help="Picks only from this many of the most likely words (1-64). Empty = the model's default."),
    dict(key="min_p", group="answers", label="Min P", kind="number", default=None, min=0, max=1, restart=True,
         placeholder="model default",
         help="Leaves out words less likely than this share of the most likely one (0-1). Empty = the model's default."),
    dict(key="fit_max_tokens", group="answers", label="Shorten answers that would not fit", kind="bool",
         default=True, restart=True,
         help="When an app asks for a longer answer than the context has room for, shorten the limit instead of "
              "refusing the request."),
    # ---------------------------------------------------------------- Memory and graphics card
    dict(key="kv_resident", group="memory", card=True, label="Context on the graphics card (tokens)", kind="int",
         default=32768, min=20480, restart=True,
         help="How much of the context stays in graphics memory; the rest streams from RAM. More is faster on "
              "long chats and takes more graphics memory. At least 20,480."),
    dict(key="expert_cache", group="memory", card=True, label="Experts on the graphics card", kind="text", default="auto",
         restart=True, placeholder="auto",
         help="The model is made of many small 'experts'. SumoServe keeps the most used ones in graphics memory and "
              "reads the others from RAM. auto = as many as fit; or a number."),
    dict(key="vram_reserve_mib", group="memory", card=True, label="Graphics memory kept free (MiB)", kind="int", default=512,
         min=0, restart=True,
         help=f"Graphics memory SumoServe leaves for {system.NAME} and your other programs."),
    dict(key="ram_keep_gib", group="memory", card=True, label="RAM kept free (GiB)", kind="number", default=8, min=0,
         restart=True,
         help=f"RAM SumoServe leaves free for {system.NAME} and your programs. It fills the rest with experts so answers "
              "come faster. 0 = no reserve."),
    dict(key="prefill", group="memory", card=True, label="Prompt reading chunk (tokens)", kind="choice", default=4096,
         choices=[(1024, "1,024"), (2048, "2,048"), (4096, "4,096"), (8192, "8,192")], restart=True,
         help="How many tokens of a prompt are read in one step. Larger reads long prompts faster and takes more "
              "graphics memory."),
    dict(key="gpu", group="memory", card=True, label="Graphics card", kind="text", default="", restart=True,
         placeholder="automatic",
         help="Which graphics card to use, by its number (0, 1, ...), or several for a split (0,1). Empty = automatic."),
    dict(key="idle_unload_min", group="memory", label="Unload the model when idle (minutes)", kind="int",
         default=30, min=0, restart=True,
         help="After this many minutes without a request, the model leaves memory so games and other programs can "
              "use it. The server keeps running and the next message loads the model again. 0 = never."),
    # ---------------------------------------------------------------- Server
    dict(key="port", group="server", label="Port", kind="int", default=DEFAULT_PORT, min=1024, max=65535,
         restart=True,
         help=f"The port the page and the API use (http://127.0.0.1:PORT). Apps that talk to SumoServe need the same "
              f"port. Default {DEFAULT_PORT}."),
    dict(key="network", group="server", label="Who can connect", kind="choice", default="local",
         choices=[("local", "This computer only"), ("lan", "Devices on my network")], restart=True,
         help="This computer only is recommended. Devices on my network lets your phone or another computer use SumoServe: "
              f"set an API key first, and {system.NAME} may ask to allow it through the firewall."),
    dict(key="api_key", group="server", label="API key", kind="secret", default="", restart=True,
         placeholder="none",
         help="When set, apps must send this key (Authorization: Bearer ...). Several keys: separate them with commas. "
              "This page asks for it once."),
    dict(key="parallel", group="server", label="Requests at once", kind="int", default=1, min=1, max=8,
         restart=True,
         help="How many requests the model works on at the same time. More takes more graphics memory; one person "
              "chatting needs 1."),
    dict(key="max_queue", group="server", label="Requests waiting", kind="int", default=None, min=0, restart=True,
         placeholder="no limit",
         help="How many requests may wait for their turn. 0 refuses a request when the model is busy. "
              "Empty = no limit."),
    dict(key="queue_timeout", group="server", label="Longest wait (seconds)", kind="number", default=None,
         min=0.1, max=600, restart=True, placeholder="no limit",
         help="Requests that wait longer than this return an error. Empty = no limit."),
    dict(key="engine_silence_s", group="server", label="Stuck request limit (seconds)", kind="int", default=300,
         min=0, restart=True,
         help="Ends a request when the engine has not responded for this long. 0 = no limit."),
    dict(key="api_monitor", group="server", label="Request monitor", kind="bool", default=False, restart=True,
         help="Keeps the last 100 requests' prompts and answers in memory so you can read them at /api-monitor. "
              "Off by default: nothing is kept."),
    # ---------------------------------------------------------------- App
    dict(key="open_page_on_start", group="app", label="Open this page when SumoServe starts", kind="bool",
         default=True, restart=False,
         help="When you open SumoServe, this page opens in your browser."),
    dict(key="load_on_start", group="app", label="Load the model when SumoServe starts", kind="bool", default=True,
         restart=False,
         help="Loads the model right away so the first answer is quick. Off: the first message loads it."),
    dict(key="start_with_windows", group="app", label=f"Start with {system.NAME}", kind="bool", default=False,
         restart=False,
         help="Starts SumoServe in the background when you sign in (no window opens; the icon appears in "
              f"{system.TRAY})."),
    dict(key="check_updates", group="app", label="Check for updates", kind="bool", default=True, restart=False,
         help="SumoServe asks amplifiedarchitect.com for a new version, new models and newer engines when it starts and about "
              "once an hour. The request holds its version number and nothing about you. A new version downloads when you "
              "click Download. A newer engine for your model, or a small SumoServe update, downloads by itself and is used "
              "when no model is loaded. Off: SumoServe asks and downloads nothing by itself. To update, use Check now in "
              "the About tab."),
    # ---------------------------------------------------------------- Expert
    dict(key="extra_engine_args", group="extra", label="Extra engine arguments", kind="text", default="",
         restart=True, placeholder="none",
         help="Passed to the engine after SumoServe's own, e.g. --kv-grow. A wrong argument stops the model from "
              "loading: empty this field to undo it."),
    dict(key="extra_server_args", group="extra", label="Extra server arguments", kind="text", default="",
         restart=True, placeholder="none",
         help="Passed to the server after SumoServe's own, e.g. --min-free-vram-mib 4000."),
]
if sys.platform == "darwin":                 # an Apple chip has one memory, and the engine shares it out by itself
    SCHEMA = [s for s in SCHEMA if not s.get("card")]
BY_KEY = {s["key"]: s for s in SCHEMA}


def defaults() -> dict:
    return {s["key"]: s["default"] for s in SCHEMA}


def _read() -> dict:
    try:
        d = json.loads(paths.steady(lambda: paths.SETTINGS.read_text(encoding="utf-8")))
        return _today(d) if isinstance(d, dict) else {}
    except (OSError, ValueError):
        return {}


def _write(d: dict) -> None:
    paths.ensure_data_dirs()
    paths.put(paths.SETTINGS, json.dumps(d, indent=1))


def _today(d: dict) -> dict:
    """The file with an older setting under its new name: "mtp" (on or off) is now a choice of "drafting"."""
    own = d.get("values")
    if isinstance(own, dict) and "mtp" in own:
        layer = own.pop("mtp")
        if layer is False:
            own.setdefault("drafting", "off")
    return d


def _ram_keep(hw: dict) -> dict:
    """The pick for this PC's RAM, for a setup made before there was one."""
    from . import hardware
    return hardware.ram_keep(hw) if "ram_keep_gib" in BY_KEY else {}


def load() -> dict:
    """{"values": every setting (default filled in), "changed": the person's own, "setup": {...}}"""
    d = _read()
    own = {k: v for k, v in (d.get("values") or {}).items() if k in BY_KEY}
    setup = d.get("setup") or {}
    vals = {**defaults(), **_ram_keep(setup.get("hardware") or {}), **(setup.get("picked") or {}), **own}
    return {"values": vals, "changed": own, "setup": d.get("setup") or {}}


def setup_info() -> dict:
    return _read().get("setup") or {}


def save_setup(**changes) -> dict:
    d = _read()
    d.setdefault("version", 1)
    d["setup"] = {**(d.get("setup") or {}), **changes}
    _write(d)
    return d["setup"]


def check(key: str, value):
    """The value, cleaned; ValueError with a sentence a person can read."""
    s = BY_KEY.get(key)
    if s is None:
        raise ValueError(f"unknown setting: {key}")
    label = s["label"]
    if value is None or value == "":
        if s["kind"] in ("text", "secret"):
            return ""
        if s["default"] is None:
            return None
        raise ValueError(f"{label}: a value is needed")
    kind = s["kind"]
    if kind == "bool":
        if isinstance(value, bool):
            return value
        if str(value).lower() in ("true", "1", "on", "yes"):
            return True
        if str(value).lower() in ("false", "0", "off", "no"):
            return False
        raise ValueError(f"{label}: on or off")
    if kind == "choice":
        for v, _ in s["choices"]:
            if str(v) == str(value):
                return v
        raise ValueError(f"{label}: one of {', '.join(t for _, t in s['choices'])}")
    if kind in ("int", "number"):
        try:
            x = float(value)
        except (TypeError, ValueError):
            raise ValueError(f"{label}: a number") from None
        if kind == "int":
            if x != int(x):
                raise ValueError(f"{label}: a whole number")
            x = int(x)
        if "min" in s and x < s["min"]:
            raise ValueError(f"{label}: at least {s['min']}")
        if "max" in s and x > s["max"]:
            raise ValueError(f"{label}: at most {s['max']}")
        return x
    text = str(value).strip()
    if key == "expert_cache" and text.lower() != "auto" and not (text.isdigit() and int(text) > 0):
        raise ValueError(f"{label}: auto or a whole number above 0")
    if key == "gpu" and text and not all(p.strip().isdigit() for p in text.split(",")):
        raise ValueError(f"{label}: card numbers separated by commas, e.g. 0 or 0,1")
    if key in ("extra_engine_args", "extra_server_args") and text:
        try:
            shlex.split(text, posix=False)
        except ValueError as e:
            raise ValueError(f"{label}: {e}") from None
    if kind == "secret" and any(c.isspace() for c in text.replace(",", "")):
        raise ValueError(f"{label}: no spaces")
    return text


def save(changes: dict) -> dict:
    """Checks every change, then writes them all (none if one is wrong). Returns {"changed": [...],
    "restart": bool (a changed setting needs a server restart)}."""
    cur = load()
    clean = {k: check(k, v) for k, v in (changes or {}).items()}
    changed = [k for k, v in clean.items() if cur["values"].get(k) != v]
    if not changed:
        return {"changed": [], "restart": False}
    if clean.get("network", cur["values"]["network"]) == "lan" and not clean.get("api_key", cur["values"]["api_key"]):
        raise ValueError("Devices on my network needs an API key: set one first")
    d = _read()
    d.setdefault("version", 1)
    own = dict(d.get("values") or {})
    for k in changed:
        own[k] = clean[k]
    d["values"] = own
    _write(d)
    return {"changed": changed, "restart": any(BY_KEY[k].get("restart") for k in changed)}


KEEP_ON_RESET = ("port", "network", "api_key", "start_with_windows", "open_page_on_start")


def reset_server_settings() -> list[str]:
    """Back to the defaults for every setting the server starts with (the way out when a setting stops it from
    starting); how it is reached (port, network, key) and the app's own choices stay. Returns the keys reset."""
    d = _read()
    own = dict(d.get("values") or {})
    gone = [k for k in own if k not in KEEP_ON_RESET]
    d["values"] = {k: v for k, v in own.items() if k in KEEP_ON_RESET}
    _write(d)
    return gone


def public_schema() -> list[dict]:
    """The schema for the page: choices as lists, the secret's value never sent."""
    out = []
    for s in SCHEMA:
        x = {k: v for k, v in s.items() if k != "card"}
        if "choices" in x:
            x["choices"] = [[v, t] for v, t in x["choices"]]
        out.append(x)
    return out


def page_values(vals: dict) -> dict:
    v = dict(vals)
    v["api_key"] = "********" if vals.get("api_key") else ""
    return v
