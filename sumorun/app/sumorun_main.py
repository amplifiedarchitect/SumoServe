# Copyright Efficiency Solutions LLC. Licensed under the PolyForm Shield License 1.0.0 (see LICENSE.md).
"""What SumoServe.exe runs."""
import os
import sys
import time

# The launcher's embedded Python puts the exe's folder on sys.path, not this file's: the app package is beside this file
HERE = os.path.dirname(os.path.abspath(__file__))
if HERE not in sys.path:
    sys.path.insert(0, HERE)


def _crash_log(text: str) -> None:
    """A GUI app has no console: the reason goes to the app log, even when the package itself cannot be imported."""
    try:
        from sumorun.host import log
        log("crash:", text)
        return
    except Exception:  # noqa: BLE001
        pass
    base = os.environ.get("SUMORUN_DATA_DIR") or os.path.join(os.environ.get("LOCALAPPDATA", HERE), "SumoServe")
    try:
        os.makedirs(os.path.join(base, "logs"), exist_ok=True)
        with open(os.path.join(base, "logs", "app.log"), "a", encoding="utf-8") as f:
            f.write(time.strftime("%Y-%m-%d %H:%M:%S ") + "crash: " + text + "\n")
    except OSError:
        pass


if __name__ == "__main__":
    try:
        from sumorun.app import main
        sys.exit(main())
    except SystemExit:
        raise
    except BaseException as e:  # noqa: BLE001
        import traceback
        _crash_log("".join(traceback.format_exception(e)))
        sys.exit(1)
