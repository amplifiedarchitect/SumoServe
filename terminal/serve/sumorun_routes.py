# Copyright Efficiency Solutions LLC. Licensed under the PolyForm Shield License 1.0.0 (see sumorun/LICENSE.md).
# Required Notice: Copyright Efficiency Solutions LLC (https://amplifiedarchitect.com/sumo)
"""SumoServe's own routes in the server: its settings for the page, "Save and restart server", and the clean stop
the SumoServe app (the host) asks for from the tray. Active only when the host started this server (SUMORUN_HOST=1).

    GET  /sumorun/state      settings (schema, groups, values), compression costs, hardware, what the running
                             server started with, and whether a saved change waits for a restart
    POST /sumorun/settings   {"set": {key: value}}: checked and saved (all or none); returns {changed, restart}
    POST /sumorun/restart    the server exits with RESTART_CODE; the host starts it again with the saved settings
    POST /sumorun/stop       the host only (X-SumoServe-Host: its token): a clean stop
    POST /sumorun/models/remove {"id"}: the model's files and prepared folder leave this PC (switch.remove); for the
                             model in use the server starts again with another one, or with none
    POST /sumorun/models/download {"id"} | /sumorun/models/cancel, GET /sumorun/download: a model downloads in the
                             background while the server runs (sumorun.fetcher), with its progress and Cancel
    POST /sumorun/drafter/download | cancel: DFlash 2's one download (sumorun.drafter); its progress is in GET /sumorun/download
    GET  /sumorun/updates    the top bar's strip: a newer SumoServe, a new model (sumorun.updates)
    POST /sumorun/updates/check | download | cancel | restart | close {"what", "which"}
"""
import _thread
import hmac
import json
import os
import sys
import threading
import time
from pathlib import Path

RESTART_CODE = 75
_exit = {"code": None, "asked": False}
ACTIVE = os.environ.get("SUMORUN_HOST") == "1"
if ACTIVE and os.environ.get("SUMORUN_APP_DIR"):
    sys.path.insert(0, str(Path(os.environ["SUMORUN_APP_DIR"]) / "app"))


def exit_code(rc: int) -> int:
    """The process exit code: RESTART_CODE after a restart request, else the server's own."""
    return _exit["code"] if _exit["code"] is not None else rc


def _end(code: int, delay: float = 0.4):
    _exit["asked"] = True

    def go():
        time.sleep(delay)                      # the answer reaches the page first
        _exit["code"] = code
        _thread.interrupt_main()               # the server's own clean stop (QUIT to the engine, then exit)
    threading.Thread(target=go, daemon=True, name="sumorun-exit").start()


_svc = None


def started(svc) -> None:
    """The server answers now: the checks for updates begin."""
    global _svc
    _svc = svc
    if ACTIVE:
        from sumorun import updates
        updates.start(_idle, _end)
        _try_engine(svc)


def _idle() -> bool:
    """No answer runs, no model is loaded, nothing downloads."""
    from sumorun import drafter, fetcher
    return not _busy() and not _svc.loaded() and not fetcher.running() and not drafter.JOB.running()


def _try_engine(svc) -> None:
    """A new engine program is proven when it loads the model; one that cannot start makes way for the one before."""
    from sumorun import components
    if not components.engine_on_trial():
        return
    load = svc.load

    def watched():
        try:
            load()
        except Exception as e:
            # not GpuBusy: a card in use says nothing about the program
            if type(e).__name__ in ("EngineDied", "EngineStuck") and components.roll_back(str(e)[:200]):
                svc.load = load
                _end(components.SWAP_CODE, 1.5)
            raise
        svc.load = load
        components.passed(False)
    svc.load = watched


def _busy() -> bool:
    """An answer is being written, or a request waits for its turn."""
    s = getattr(_svc, "status", None) or {}
    return bool(s.get("busy") or s.get("queued") or getattr(_svc, "live_reqs", None))


def _running(settings) -> dict:
    from sumorun import paths
    try:
        return json.loads((paths.RUN_DIR / "running.json").read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}


def _page() -> str:
    """Whose page this server serves: a page that came from another one opens again."""
    from sumorun import __version__, components
    return f"{__version__} {components.server_dir().name}"


def state() -> dict:
    from sumorun import __version__, PRODUCT, components, compression, drafter, fetcher, hardware, models, paths, settings, switch, system, updates
    st = settings.load()
    vals = st["values"]
    autostart_state = system.autostart.state()            # read from the system every time
    if paths.TEST:                                        # a test copy never starts at sign-in (paths.TEST)
        autostart_state = {"on": False, "reason": f"this copy runs on a test data folder, so {system.NAME} never starts it"}
    vals["start_with_windows"] = autostart_state["on"]
    run = _running(settings)
    setup = st["setup"]
    now = {**vals, "drafting": drafter.used(vals["drafting"], setup)}      # DFlash 2 counts once a start would use it
    pending = sorted(k for k, s in settings.BY_KEY.items()
                     if s.get("restart") and k in run and run.get(k) != now.get(k))
    model = models.CATALOG.get(switch.current(setup), {})
    levels = compression.offered(hardware.engine_for(setup.get("hardware") or {}))

    def table(context: int) -> list:
        return [row for row in compression.table(context) if row["id"] in {lv["id"] for lv in levels}]
    return {
        "product": PRODUCT, "system": system.NAME, "version": __version__, "page": _page(),
        "start_with_windows": autostart_state,
        "groups": [{"id": g, "label": l, "help": h} for g, l, h in settings.GROUPS],
        "schema": [{**x, "choices": [[lv["id"], lv["label"]] for lv in levels]} if x["key"] == "compression" else x for x in settings.public_schema()],
        "values": settings.page_values(vals),
        "changed": sorted(st["changed"]),
        "running": settings.page_values(run) if run else {},
        "pending_restart": pending,
        "compression": {"info": compression.INFO, "measured": compression.MEASURED,
                        "levels": table(int(vals["context_length"])),
                        "by_context": {str(c): table(c) for c, _ in settings.CONTEXT_CHOICES}},
        "hardware": setup.get("hardware") or {},
        "model": {"title": model.get("title"), "quant": model.get("quant"), "license": model.get("license"),
                  "files": setup.get("files") or {}, "prepared": setup.get("prepared") or {}},
        "no_model": _no_model(),
        "next_model": _next_model(models, switch, setup),
        "folders": {"download": str(switch.own_folders(setup)[0]), "mine": [str(d) for d in switch.their_folders(setup)]},
        "models": _models(models, setup),
        "models_later": [{"title": m["title"], "build_title": m["build_title"], "hf": models.hf_page(m)}
                         for m in models.later()],
        "download": fetcher.state(),
        "drafter": drafter.view(vals, setup),
        "updates": updates.view(),
    }


def _next_model(models, switch, setup: dict) -> str | None:
    """The model that takes over when the one in use is removed, as the Remove question names it."""
    m = models.CATALOG.get(switch.next_model(setup) or "")
    return f"{m['title']} {m['build_title']}" if m else None


def _no_model() -> bool:
    """SumoServe runs without a model: the person skipped it at the first start."""
    return bool(getattr(_svc, "no_model", False))


def _connect(model_id: str) -> None:
    """The first model is on this PC: SumoServe sets it up and starts with it. No click."""
    from sumorun import switch
    switch.use(model_id)
    print(f"[sumo-run] {model_id} is on this PC: the server stops; the app sets the model up and starts it again", flush=True)
    _end(RESTART_CODE, 2.5)                   # the page reads "done" first


def _models(models, setup: dict) -> list:
    """The picker: the approved models, which one runs, which are prepared on this PC, which have all
    their files on this PC (the person's folder, the download folder, beside the current model: switch.on_disk) and
    the Hugging Face address of each file (the Download button's tip)."""
    from sumorun import switch
    current = switch.current(setup)
    out = []
    for mid, m in models.CATALOG.items():
        have = switch.on_disk(m, setup)
        here = mid == current or switch.complete(m, have)
        if not models.offered(mid, current, setup.get("hardware"), here):      # not run on SumoServe, or not on this card
            continue
        need = sum(f["bytes"] for f in m["files"] if f["role"] not in have)
        out.append({"id": mid, "title": m["title"], "build": m["quant"], "build_title": m["build_title"],
                    "group": m["group"], "summary": m["summary"], "download_gb": models.download_gb(m),
                    "prepared_gb": m["prepared_gb"], "fits_card_gib": m["fits_card_gib"], "card_gib": m["card_gib"],
                    "tested": m["tested"], "beta": bool(m.get("beta")), "family": m["family"], "family_title": m["family_title"],
                    "maker": m["maker"], "size": m["size"], "good_at": m["good_at"], "uncensored": m["uncensored"],
                    "memory_gb": m.get("memory_gb"),
                    "known_issues": m["known_issues"], "hf": models.hf_page(m), "current": mid == current,
                    "prepared": models.is_prepared(m, switch.prep_dir(mid, setup)),
                    "on_disk": here, "newer": m.get("newer"),
                    "need_gb": 0 if mid == current else round(need / 1e9, 1),
                    "urls": [models.url(m, f) for f in m["files"]]})
    return out


PICTURES = ("/web/sumorun-mark.png", "/web/sumorun-icon.png")


def handle_get(h, path: str) -> bool:
    if not ACTIVE:
        return False
    if path == "/config":                      # the run config is written anew at each start: Advanced settings
        h._json(200, {"keys": []})
        return True
    if path in PICTURES:                       # the brand mark and icon (the server's /web/ route serves no PNG)
        body = (Path(__file__).resolve().parent / "web" / path[len("/web/"):]).read_bytes()
        h.send_response(200)
        h.send_header("Content-Type", "image/png")
        h.send_header("Cache-Control", "max-age=86400")
        h.send_header("Content-Length", str(len(body)))
        h.end_headers()
        h.wfile.write(body)
        return True
    if path == "/sumorun/bench":
        if h._authorized():
            h._json(200, {"runs": _bench_runs()})
        return True
    if path == "/sumorun/download":
        if h._authorized():
            from sumorun import drafter, fetcher
            h._json(200, {"download": fetcher.state(), "drafter": drafter.JOB.state()})
        return True
    if path == "/sumorun/updates":
        if h._authorized():
            from sumorun import updates
            h._json(200, {"updates": updates.view(), "page": _page()})
        return True
    if path != "/sumorun/state":
        return False
    if h._authorized():
        h._json(200, state())
    return True


# The Benchmark tab: the page runs the standard test (web/bench.js) and keeps each run here, newest
# first, so the history survives a restart and a new install over this one (the data folder stays).
BENCH_KEEP = 200
BENCH_MAX_BYTES = 256 * 1024


def _bench_file() -> Path:
    from sumorun import paths
    return paths.DATA_DIR / "benchmarks.json"


def _bench_runs() -> list:
    try:
        runs = json.loads(_bench_file().read_text(encoding="utf-8"))
        return runs if isinstance(runs, list) else []
    except (OSError, ValueError):
        return []


def _bench_save(run: dict) -> dict:
    run = {**run, "id": f"{int(time.time() * 1000):x}", "saved": time.time()}
    runs = [run] + _bench_runs()
    f = _bench_file()
    f.parent.mkdir(parents=True, exist_ok=True)
    tmp = f.with_name(f.name + ".tmp")
    tmp.write_text(json.dumps(runs[:BENCH_KEEP], indent=1), encoding="utf-8")
    os.replace(tmp, f)
    return run


def _from_host(h) -> bool:
    tok = os.environ.get("SUMORUN_HOST_TOKEN", "")
    return bool(tok) and hmac.compare_digest(h.headers.get("X-SumoServe-Host", ""), tok)


def _updates(h, path: str, body: bytes) -> None:
    from sumorun import updates
    act, answer = path.rsplit("/", 1)[-1], {}
    try:
        req = json.loads(body or b"{}")
        req = req if isinstance(req, dict) else {}
        what = req.get("what") if req.get("what") in ("model", "parts") else "app"
        if act == "check":
            answer = {"answer": updates.check_now()}
        elif act == "download":
            updates.start_parts() if what == "parts" else updates.start_download()
        elif act == "cancel":
            updates.PARTS.cancel() if what == "parts" else updates.cancel()
        elif act == "restart":
            updates.restart(_busy, _end)
        elif act == "close":
            updates.close(what, str(req.get("which") or "")[:100])
        else:
            h._json(404, {"error": {"message": "not found"}})
            return
    except (ValueError, OSError) as e:
        h._json(400, {"error": {"type": "invalid_request_error", "message": str(e)}})
        return
    h._json(200, {**answer, "updates": updates.view(), "page": _page()})


def handle_post(h, path: str) -> bool:
    if not ACTIVE:
        return False
    if path == "/config":
        h._body()
        h._json(404, {"error": {"message": "SumoServe keeps its settings in Advanced settings"}})
        return True
    if not path.startswith("/sumorun/"):
        return False
    body = h._body()
    if path == "/sumorun/stop":
        if not _from_host(h):
            h._json(403, {"error": {"message": "only the SumoServe app stops the server"}})
            return True
        h._json(202, {"stopping": True})
        _end(0)
        return True
    if path == "/sumorun/updates/restart" and _from_host(h):
        _updates(h, path, body)
        return True
    if not h._authorized() or not h._own_page("SumoServe's settings can be changed"):
        return True
    if path.startswith("/sumorun/updates/"):
        _updates(h, path, body)
        return True
    if path == "/sumorun/bench/save":
        try:
            run = json.loads(body or b"{}")
        except ValueError:
            run = None
        if not isinstance(run, dict) or not isinstance(run.get("steps"), list) or len(body or b"") > BENCH_MAX_BYTES:
            h._json(400, {"error": {"type": "invalid_request_error", "message": "not a benchmark run"}})
            return True
        h._json(200, {"run": _bench_save(run)})
        return True
    if path in ("/sumorun/models/download", "/sumorun/models/cancel"):
        from sumorun import fetcher
        try:
            mid = str(json.loads(body or b"{}").get("id") or "")
            got = fetcher.cancel() if path.endswith("/cancel") else \
                fetcher.start(mid, on_done=(lambda: _connect(mid)) if _no_model() else None)
        except ValueError as e:
            h._json(400, {"error": {"type": "invalid_request_error", "message": str(e)}})
            return True
        h._json(202 if path.endswith("/download") else 200, {"download": got})
        return True
    if path in ("/sumorun/drafter/download", "/sumorun/drafter/cancel"):
        from sumorun import drafter
        try:
            got = drafter.JOB.cancel() if path.endswith("/cancel") else drafter.start()
        except (ValueError, OSError) as e:
            h._json(400, {"error": {"type": "invalid_request_error", "message": str(e)}})
            return True
        h._json(202 if path.endswith("/download") else 200, {"drafter": got})
        return True
    if path == "/sumorun/pick-folder":
        from sumorun import system
        if h.client_address[0] not in ("127.0.0.1", "::1"):      # the window opens where SumoServe runs
            h._json(400, {"error": {"type": "invalid_request_error", "message": "Browse works on the computer SumoServe runs on."}})
            return True
        try:
            req = json.loads(body or b"{}")
            got = system.pick_folder(str(req.get("title") or "Choose a folder")[:120], str(req.get("start") or ""))
        except RuntimeError:
            h._json(409, {"error": {"type": "invalid_request_error", "message": "A folder window is already open."}})
        except (ValueError, OSError) as e:
            h._json(500, {"error": {"type": "server_error", "message": str(e)}})
        else:
            h._json(200, {"path": got})
        return True
    if path in ("/sumorun/models/use", "/sumorun/models/verify", "/sumorun/restart", "/sumorun/models/remove",
                "/sumorun/models/folder", "/sumorun/models/connect"):
        from sumorun import drafter, fetcher
        if _exit["asked"]:                     # this server is ending: the next one answers with the new state
            h._json(409, {"error": {"type": "invalid_request_error", "message": "SumoServe is starting again. Try again in a moment."}})
            return True
        job = next((j for j in (fetcher.MODEL, drafter.JOB) if j.running()), None)
        if job:                                # a restart would end the download
            h._json(409, {"error": {"type": "invalid_request_error", "message":
                                    f"{job.state().get('title')} is downloading. Cancel it or wait for it to finish."}})
            return True
    if path == "/sumorun/models/folder":       # where the next models download to
        from sumorun import switch
        try:
            switch.set_download_folder(str(json.loads(body or b"{}").get("path") or ""))
        except (ValueError, OSError) as e:
            h._json(400, {"error": {"type": "invalid_request_error", "message": str(e)}})
            return True
        h._json(200, {"folders": state()["folders"]})
        return True
    if path == "/sumorun/models/connect":      # model files the person has
        from sumorun import models, switch
        try:
            ids = switch.connect_folder(str(json.loads(body or b"{}").get("path") or ""))
        except (ValueError, OSError) as e:
            h._json(400, {"error": {"type": "invalid_request_error", "message": str(e)}})
            return True
        found = [f"{models.CATALOG[i]['title']} {models.CATALOG[i]['build_title']}" for i in ids]
        start = _no_model()
        if start:
            _connect(ids[0])
        h._json(200, {"found": found, "restarting": start})
        return True
    if path == "/sumorun/models/remove":
        from sumorun import switch
        try:
            got = switch.remove(str(json.loads(body or b"{}").get("id") or ""))
        except (ValueError, OSError) as e:
            h._json(400, {"error": {"type": "invalid_request_error", "message": str(e)}})
            return True
        h._json(202 if got.get("restarting") else 200, {"removed": got})
        if got.get("restarting"):
            print("[sumo-run] the model in use is removed: the server stops; the app deletes its files and starts it again",
                  flush=True)
            _end(RESTART_CODE)
        return True
    if path in ("/sumorun/models/use", "/sumorun/models/verify"):
        from sumorun import switch
        try:
            if path.endswith("/use"):
                switch.use(str(json.loads(body or b"{}").get("id") or ""))
            else:
                switch.verify()
        except ValueError as e:
            h._json(400, {"error": {"type": "invalid_request_error", "message": str(e)}})
            return True
        h._json(202, {"restarting": True})
        print(f"[sumo-run] {path}: the server stops; the app sets the model up and starts it again", flush=True)
        _end(RESTART_CODE)
        return True
    if path == "/sumorun/restart":
        h._json(202, {"restarting": True})
        print("[sumo-run] restart asked from the page: the server stops and starts again with the saved settings",
              flush=True)
        _end(RESTART_CODE)
        return True
    if path == "/sumorun/settings":
        from sumorun import drafter, settings, system, updates
        try:
            req = json.loads(body or b"{}")
            changes = dict(req.get("set") or {})
            asks = str(changes.get("drafting")) == "dflash2"
            why = asks and drafter.problem(settings.setup_info())
            if why:
                raise ValueError(f"{settings.BY_KEY['drafting']['label']}: {why}")
            if changes.get("api_key") == "********":          # the page shows the mask, never the key
                changes.pop("api_key")
            if asks and not drafter.ready() and not drafter.JOB.running():
                for k, v in changes.items():
                    settings.check(k, v)
                drafter.start()                               # MTP drafts until it is here; the page then restarts the server
            res = settings.save(changes)
            if "start_with_windows" in changes:
                system.autostart.apply(bool(settings.load()["values"]["start_with_windows"]))
            if "check_updates" in changes:
                updates.poke()
        except ValueError as e:
            h._json(400, {"error": {"type": "invalid_request_error", "message": str(e)}})
            return True
        except OSError as e:
            h._json(500, {"error": {"type": "server_error", "message": f"the settings cannot be written: {e}"}})
            return True
        st = state()
        h._json(200, {**res, "pending_restart": st["pending_restart"], "values": st["values"], "drafter": st["drafter"]})
        return True
    h._json(404, {"error": {"message": "not found"}})
    return True
