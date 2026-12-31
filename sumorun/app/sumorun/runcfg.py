# Copyright Efficiency Solutions LLC. Licensed under the PolyForm Shield License 1.0.0 (see LICENSE.md).
"""Settings + setup -> the engine's run config (DATA_DIR\\run\\engine.json), the server's arguments and environment.
Written anew at every server start, so a saved setting is what the next start uses."""
import json
import os
import shlex
from types import SimpleNamespace

from . import components, compression, drafter, hardware, models, paths, settings, setup_flow


def build(vals: dict | None = None, setup: dict | None = None) -> tuple[dict, list, dict]:
    """(run config, server argv after server.py, environment additions)"""
    st = settings.load()
    vals = vals or st["values"]
    if setup is None and setup_flow.later():     # no model connected: the page and its settings, no engine
        return {}, _argv(vals, "none"), _env(vals)
    setup = setup or st["setup"]
    hw, gpu = hardware.one_kind(setup.get("hardware") or {}, vals.get("gpu") or "")
    setup, vals = {**setup, "hardware": hw}, {**vals, "gpu": gpu}
    cfg = _config(vals, setup)
    vals = {**vals, "parallel": hardware.parallel(int(vals["parallel"]), setup.get("hardware") or {}, setup["files"],
                                                  int(vals["context_length"]))}
    # tests: the server's stand-in engine (no model, no GPU)
    return cfg, _argv(vals, "mock" if os.environ.get("SUMORUN_ENGINE") == "mock" else "sumoserve"), _env(vals)


def _config(vals: dict, setup: dict) -> dict:
    files, hw = setup["files"], setup.get("hardware") or {}
    # a setup record without the build's name: the model it is for says it
    prep = {"quant": models.CATALOG.get(setup.get("model"), {}).get("quant"), **setup["prepared"]}
    family = models.FAMILIES[prep.get("family", "qwen4")]
    # an older card (GTX 10 series, Volta) runs the CUDA 12 engine; the picture reader stays engine\\'s (CPU)
    kind = hardware.engine_for(hw)
    exe = components.engine(family.ID, family.INFO["engine"], kind)
    if kind in ("cuda12", "sycl", "hip") and not exe.is_file():
        raise RuntimeError(f"{family.INFO['title']} needs an {'NVIDIA RTX' if kind in ('sycl', 'hip') else 'RTX'} 20-series or newer card in this version of SumoServe. "
                           "Choose a Qwen4-35B-A3B build in Advanced settings.")
    run = family.launch(SimpleNamespace(
        vals=vals, hw=hw, files=files, prep=prep, ctx=int(vals["context_length"]), kv=compression.kv(vals["compression"], kind),
        server=paths.SERVER_DIR, vision_exe=paths.VISION_EXE if paths.VISION_EXE.is_file() else None))
    cfg = {
        "exe": str(exe), "args": run["args"], "cwd": str(paths.SERVER_DIR), "tokenizer": run["tokenizer"],
        "model_name": run["model_name"], **run["config"],
        "log": str(paths.LOGS / "engine.log"), "lib_dirs": [str(components.libraries(kind) / ("rocm/bin" if kind == "hip" and os.name == "nt" else "."))],
        # "off": no DFlash 2; the draft layer has its own keys (families/qwen4.py). Never "mtp": false, which removes every drafter
        "drafting": "off", **({"drafting": "dflash2", "draft_data_dir": str(drafter.HOME)}
                              if vals.get("drafting") == "dflash2" and not drafter.problem(setup) else {}),
        "open_browser": False, "lazy_load": True,
        "fit_max_tokens": bool(vals["fit_max_tokens"]),
        "engine_silence_s": int(vals["engine_silence_s"]),
        "api_monitor": bool(vals["api_monitor"]),
        "idle_unload_s": int(vals["idle_unload_min"]) * 60,
    }
    if kind in ("metal", "sycl", "hip"):
        cfg["backend"] = kind
    if kind != "metal":
        cfg["env"] = {"SUMOSERVE_RAM_KEEP_GIB": f"{float(vals['ram_keep_gib']):g}"}
    if int(vals["reasoning_budget_tokens"] or 0):
        cfg["reasoning_budget_tokens"] = int(vals["reasoning_budget_tokens"])
    samp = {k: vals[k] for k in ("temperature", "top_p", "top_k", "min_p") if vals.get(k) is not None}
    if samp:
        cfg["sampling"] = samp
    if vals.get("gpu"):
        cfg["gpu"] = vals["gpu"]
    if vals.get("extra_engine_args"):
        cfg["user_args"] = _words(vals["extra_engine_args"])
    if run["vision_model"]:
        # a Mac's picture reader runs on its GPU; elsewhere the card's memory is the model's
        cfg["vision"] = {"exe": str(paths.VISION_EXE), "mmproj": files["mmproj"], "model": run["vision_model"],
                         "gpu": kind == "metal", "max_tokens": 1024 if kind == "metal" else 300,
                         "threads": max(2, min(8, (os.cpu_count() or 8) // 2))}
    return cfg


def _words(arguments: str) -> list:
    return shlex.split(arguments, posix=os.name != "nt")          # Windows' paths keep their backslashes


def _argv(vals: dict, engine: str) -> list:
    host = "0.0.0.0" if vals["network"] == "lan" else "127.0.0.1"
    argv = ["--engine", engine, "--port", str(int(vals["port"])), "--host", host, "--offline"]
    if engine == "sumoserve":
        argv += ["--config", str(paths.RUN_CONFIG), "--lazy", "--parallel", str(int(vals["parallel"]))]
        if vals.get("max_queue") is not None:
            argv += ["--max-queue", str(int(vals["max_queue"]))]
        if vals.get("queue_timeout") is not None:
            argv += ["--queue-timeout", f"{float(vals['queue_timeout']):g}"]
    if vals.get("extra_server_args"):
        argv += _words(vals["extra_server_args"])
    return argv


def _env(vals: dict) -> dict:
    # the engine's own per-user state (process records, tuning) in SumoServe's folder, never shared with another
    # SumoServe on the PC: the engine keeps that state under %LOCALAPPDATA% and %APPDATA%, on macOS and Linux in the XDG folders
    home = paths.DATA_DIR / "engine-state"
    own = {"LOCALAPPDATA": str(home / "Local"), "APPDATA": str(home / "Roaming")} if os.name == "nt" else \
        {"XDG_STATE_HOME": str(home / "state"), "XDG_DATA_HOME": str(home / "data"),
         "SUMOSERVE_SETTINGS_FILE": str(home / "settings.json")}
    env = {**own, "SUMORUN_HOST": "1", "SUMORUN_APP_DIR": str(paths.APP_DIR), "SUMORUN_DATA_DIR": str(paths.DATA_DIR),
           "SUMORUN_SERVER_DIR": str(paths.SERVER_DIR),
           "PYTHONUTF8": "1", "PYTHONIOENCODING": "utf-8", **({"SUMORUN_TEST": "1"} if paths.TEST else {})}
    if vals.get("api_key"):
        env["SUMOSERVE_API_KEY"] = vals["api_key"]
    return env


def write() -> tuple[list, dict]:
    cfg, argv, env = build()
    paths.ensure_data_dirs()
    paths.put(paths.RUN_CONFIG, json.dumps(cfg, indent=1))
    # what this start used: the page compares it with the saved settings to show a pending restart
    st = settings.load()
    used = {**st["values"], "drafting": drafter.used(st["values"]["drafting"], st["setup"])}
    (paths.RUN_DIR / "running.json").write_text(json.dumps(used, indent=1), encoding="utf-8")
    return argv, env
