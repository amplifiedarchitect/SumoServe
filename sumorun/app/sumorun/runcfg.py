# Copyright Efficiency Solutions LLC. Licensed under the PolyForm Shield License 1.0.0 (see LICENSE.md).
"""Settings + setup -> the engine's run config (DATA_DIR\\run\\engine.json), the server's arguments and environment.
Written anew at every server start, so a saved setting is what the next start uses."""
import json
import os
import shlex
import sys
from pathlib import Path

from . import compression, hardware, paths, settings


def _set_flag(args: list, flag: str, value=None) -> list:
    """args with `flag value` replaced (or added); value None removes the flag (and its value)."""
    out, i = [], 0
    while i < len(args):
        if args[i] == flag:
            i += 2 if (i + 1 < len(args) and not str(args[i + 1]).startswith("--")) else 1
            continue
        out.append(args[i])
        i += 1
    if value is True:
        out.append(flag)
    elif value is not None and value is not False:
        out += [flag, str(value)]
    return out


def build(vals: dict | None = None, setup: dict | None = None) -> tuple[dict, list, dict]:
    """(run config, server argv after server.py, environment additions)"""
    st = settings.load()
    vals = vals or st["values"]
    setup = setup or st["setup"]
    sys.path.insert(0, str(paths.SERVER_DIR))
    from sumoserve_control import qwen4_family as q   # the engine's own argument rules for this model

    prep, files = setup["prepared"], setup["files"]
    fn = prep.get("family") == "qwen3.8-flash-next"
    ink = prep.get("family") == "inkling-2-mini"
    hw = setup.get("hardware") or {}
    cards = hw.get("gpus") or [{}]
    ctx = int(vals["context_length"])
    kv = compression.BY_ID[vals["compression"]]["kv"]
    vision = bool(vals["vision"]) and paths.VISION_EXE.is_file() and files.get("mmproj") and not ink
    if ink:
        # Inkling-2-Mini: the engine's own arguments for it (setup.py install_inkling2, adopt.plan): the model,
        # the context, the KV format it has (fp16/fp8/k8v8/k8v4: the level's nearest), its own picture reader, no drafter
        # (its DFlash 2 file is not downloaded); the Qwen4 engine's flags below are not its
        args = ["--native", files["shard1"], "--max-context", str(ctx), "--kv", "k8v8" if kv == "int8" else "k8v4"]
        if vals["vision"] and files.get("mmproj"):
            args += ["--vision", files["mmproj"]]
        args += ["--draft", "off"]
    elif fn:
        # Qwen3.8-Flash-Next: the engine's own arguments for it
        args = ["--pack", prep["pack"], "--native", files["shard1"], "--ple-gguf", files["shard2"],
                "--expert-profile", str(paths.SERVER_DIR / "data" / "expert-profile.bin"),
                "--spec", "4", "--spec-min-p", "0.5", "--max-context", str(ctx)]
    else:
        args = q.gguf_engine_args(prep["trunk"], files["shard2"], pack=prep["pack"], profile=prep["profile"],
                                  vision=files.get("mmproj") if vision else None, ctx=ctx, kv=kv,
                                  vram_gb=max((c.get("vram_gib") or 0) for c in cards) or None,
                                  ram_gb=(hw.get("ram") or {}).get("total_gib"), backend="cuda")
    if not ink:
        args = _set_flag(args, "--kv", kv)                       # the person's level, never swapped for a default
        args = _set_flag(args, "--kv-resident", min(int(vals["kv_resident"]), ctx) if ctx >= 20480 else None)
        args = _set_flag(args, "--expert-cache", vals["expert_cache"] or "auto")
        args = _set_flag(args, "--prefill", int(vals["prefill"]))
        args = _set_flag(args, "--vram-reserve-mib", int(vals["vram_reserve_mib"]))
        args = _set_flag(args, "--vision", True if vision else None)

    # an older card (GTX 10 series, Volta) runs the CUDA 12 engine; the picture reader stays engine\\'s (CPU)
    # each family has its own engine (kernels compiled for one model shape): Flash-Next's sumoserve-engine-fn.exe
    eng_dir = paths.ENGINE12_DIR if hardware.engine_for(hw) == "cuda12" else paths.ENGINE_DIR
    if fn and eng_dir == paths.ENGINE12_DIR:
        raise RuntimeError("Qwen3.8-Flash-Next needs an RTX 20-series or newer card in this version of SumoServe. "
                           "Choose a Qwen4-35B-A3B build in Advanced settings.")
    exe = "sumoserve-engine-inkling.exe" if ink else "sumoserve-engine-fn.exe" if fn else paths.ENGINE_EXE.name
    cfg = {
        "exe": str(eng_dir / exe), "args": args, "cwd": str(paths.SERVER_DIR),
        "tokenizer": prep["tokenizer"] if ink else str(Path(prep["pack"]) / "tokenizer"),
        # Qwen4's name stays the one it always had (every build), so a saved provider in Sumo keeps its model id
        "model_name": "inkling-2-mini" if ink else "qwen3.8-flash-next" if fn else "qwen4-35b-a3b",
        **({"arch": "inkling2_loop"} if ink else {} if fn else {"arch": q.ARCH}),
        "log": str(paths.LOGS / "engine.log"), "lib_dirs": [str(eng_dir)], "drafting": "off",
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
    if vals["mtp"] and prep.get("mtp") and not fn:
        cfg[q.MTP_CONFIG_KEY] = prep["mtp"]
        cfg[q.MTP_MODE_KEY] = "on"
        cfg[q.MTP_SPEC_CONFIG_KEY] = int(vals["mtp_spec"])
    if vision:
        cfg["vision"] = {"exe": str(paths.VISION_EXE), "mmproj": files["mmproj"],
                         "model": files["shard1"] if fn else prep["trunk"],
                         "gpu": False, "max_tokens": 300, "threads": max(2, min(8, (os.cpu_count() or 8) // 2))}

    host = "0.0.0.0" if vals["network"] == "lan" else "127.0.0.1"
    argv = ["--engine", "sumoserve", "--config", str(paths.RUN_CONFIG), "--port", str(int(vals["port"])),
            "--host", host, "--offline", "--lazy", "--parallel", str(int(vals["parallel"]))]
    if vals.get("max_queue") is not None:
        argv += ["--max-queue", str(int(vals["max_queue"]))]
    if vals.get("queue_timeout") is not None:
        argv += ["--queue-timeout", f"{float(vals['queue_timeout']):g}"]
    if vals.get("extra_server_args"):
        argv += shlex.split(vals["extra_server_args"], posix=False)
    # the engine's own per-user state (process records, tuning) in SumoServe's folder, never shared with another
    # SumoServe on the PC: the engine keeps that state under %LOCALAPPDATA% and %APPDATA%
    home = paths.DATA_DIR / "engine-state"
    if os.environ.get("SUMORUN_ENGINE") == "mock":     # tests: the server's stand-in engine (no model, no GPU)
        argv = ["--engine", "mock", "--port", str(int(vals["port"])), "--host", host, "--offline"]
        if vals.get("extra_server_args"):
            argv += shlex.split(vals["extra_server_args"], posix=False)
    env = {"LOCALAPPDATA": str(home / "Local"), "APPDATA": str(home / "Roaming"),
           "SUMORUN_HOST": "1", "SUMORUN_APP_DIR": str(paths.APP_DIR), "SUMORUN_DATA_DIR": str(paths.DATA_DIR),
           "PYTHONUTF8": "1", "PYTHONIOENCODING": "utf-8", **({"SUMORUN_TEST": "1"} if paths.TEST else {})}
    if vals.get("api_key"):
        env["SUMOSERVE_API_KEY"] = vals["api_key"]
    return cfg, argv, env


def write() -> tuple[list, dict]:
    cfg, argv, env = build()
    paths.ensure_data_dirs()
    tmp = paths.RUN_CONFIG.with_suffix(".tmp")
    tmp.write_text(json.dumps(cfg, indent=1), encoding="utf-8")
    os.replace(tmp, paths.RUN_CONFIG)
    # what this start used: the page compares it with the saved settings to show a pending restart
    (paths.RUN_DIR / "running.json").write_text(json.dumps(settings.load()["values"], indent=1), encoding="utf-8")
    return argv, env
