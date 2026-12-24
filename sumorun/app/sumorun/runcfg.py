# Copyright Efficiency Solutions LLC. Licensed under the PolyForm Shield License 1.0.0 (see LICENSE.md).
"""Settings + setup -> the engine's run config (DATA_DIR\\run\\engine.json), the server's arguments and environment.
Written anew at every server start, so a saved setting is what the next start uses."""
import json
import os
import shlex
from types import SimpleNamespace

from . import components, compression, hardware, models, paths, settings, setup_flow


def build(vals: dict | None = None, setup: dict | None = None) -> tuple[dict, list, dict]:
    """(run config, server argv after server.py, environment additions)"""
    st = settings.load()
    vals = vals or st["values"]
    if setup is None and setup_flow.later():     # no model connected: the page and its settings, no engine
        return {}, _argv(vals, "none"), _env(vals)
    cfg = _config(vals, setup or st["setup"])
    # tests: the server's stand-in engine (no model, no GPU)
    return cfg, _argv(vals, "mock" if os.environ.get("SUMORUN_ENGINE") == "mock" else "sumoserve"), _env(vals)


def _config(vals: dict, setup: dict) -> dict:
    prep, files, hw = setup["prepared"], setup["files"], setup.get("hardware") or {}
    family = models.FAMILIES[prep.get("family", "qwen4")]
    # an older card (GTX 10 series, Volta) runs the CUDA 12 engine; the picture reader stays engine\\'s (CPU)
    kind = hardware.engine_for(hw)
    exe = components.engine(family.ID, family.INFO["engine"], kind)
    if kind == "cuda12" and not exe.is_file():
        raise RuntimeError(f"{family.INFO['title']} needs an RTX 20-series or newer card in this version of SumoServe. "
                           "Choose a Qwen4-35B-A3B build in Advanced settings.")
    run = family.launch(SimpleNamespace(
        vals=vals, hw=hw, files=files, prep=prep, ctx=int(vals["context_length"]), kv=compression.BY_ID[vals["compression"]]["kv"],
        server=paths.SERVER_DIR, vision_exe=paths.VISION_EXE if paths.VISION_EXE.is_file() else None))
    cfg = {
        "exe": str(exe), "args": run["args"], "cwd": str(paths.SERVER_DIR), "tokenizer": run["tokenizer"],
        "model_name": run["model_name"], **run["config"],
        "log": str(paths.LOGS / "engine.log"), "lib_dirs": [str(components.libraries(kind))], "drafting": "off",
        "open_browser": False, "lazy_load": True,
        "fit_max_tokens": bool(vals["fit_max_tokens"]),
        "engine_silence_s": int(vals["engine_silence_s"]),
        "api_monitor": bool(vals["api_monitor"]),
        "idle_unload_s": int(vals["idle_unload_min"]) * 60,
        "env": {"SUMOSERVE_RAM_KEEP_GIB": f"{float(vals['ram_keep_gib']):g}"},
    }
    if int(vals["reasoning_budget_tokens"] or 0):
        cfg["reasoning_budget_tokens"] = int(vals["reasoning_budget_tokens"])
    samp = {k: vals[k] for k in ("temperature", "top_p", "top_k", "min_p") if vals.get(k) is not None}
    if samp:
        cfg["sampling"] = samp
    if vals.get("gpu"):
        cfg["gpu"] = vals["gpu"]
    if vals.get("extra_engine_args"):
        cfg["user_args"] = shlex.split(vals["extra_engine_args"], posix=False)
    if run["vision_model"]:
        cfg["vision"] = {"exe": str(paths.VISION_EXE), "mmproj": files["mmproj"], "model": run["vision_model"],
                         "gpu": False, "max_tokens": 300, "threads": max(2, min(8, (os.cpu_count() or 8) // 2))}
    return cfg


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
        argv += shlex.split(vals["extra_server_args"], posix=False)
    return argv


def _env(vals: dict) -> dict:
    # the engine's own per-user state (process records, tuning) in SumoServe's folder, never shared with another
    # SumoServe on the PC: the engine keeps that state under %LOCALAPPDATA% and %APPDATA%
    home = paths.DATA_DIR / "engine-state"
    env = {"LOCALAPPDATA": str(home / "Local"), "APPDATA": str(home / "Roaming"),
           "SUMORUN_HOST": "1", "SUMORUN_APP_DIR": str(paths.APP_DIR), "SUMORUN_DATA_DIR": str(paths.DATA_DIR),
           "SUMORUN_SERVER_DIR": str(paths.SERVER_DIR),
           "PYTHONUTF8": "1", "PYTHONIOENCODING": "utf-8", **({"SUMORUN_TEST": "1"} if paths.TEST else {})}
    if vals.get("api_key"):
        env["SUMOSERVE_API_KEY"] = vals["api_key"]
    return env


def write() -> tuple[list, dict]:
    cfg, argv, env = build()
    paths.ensure_data_dirs()
    tmp = paths.RUN_CONFIG.with_suffix(".tmp")
    tmp.write_text(json.dumps(cfg, indent=1), encoding="utf-8")
    os.replace(tmp, paths.RUN_CONFIG)
    # what this start used: the page compares it with the saved settings to show a pending restart
    (paths.RUN_DIR / "running.json").write_text(json.dumps(settings.load()["values"], indent=1), encoding="utf-8")
    return argv, env
