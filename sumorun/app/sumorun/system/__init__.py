# Copyright Efficiency Solutions LLC. Licensed under the PolyForm Shield License 1.0.0 (see LICENSE.md).
"""What Windows, macOS and Linux do differently, under the same names in one module each:

    NAME, COMPUTER, TRAY the words the page uses: "Windows", "PC", "the notification area"
    Instance             one SumoServe at a time, and the request to stop it
    autostart            the start at sign-in: apply(on), state()
    pick_folder          the system's own folder window; RuntimeError("busy") while one is open
    open_url             Sumo when it is installed (not on Linux), else the default browser; OSError when this session has none
    show_tab             the browser tab with this mark in its title comes to the front (not on Linux); False when none is open
    CHILD, end_tree      how a program is started without a window, and ended with everything it started
    store_build          a store (apt on Linux) installed this copy and updates it
    server_env           what the server needs in its environment on this system
    start_update         the program that puts a downloaded update in place and starts it
"""
import sys

if sys.platform == "win32":
    from .windows import *
elif sys.platform == "darwin":
    from .mac import *
else:
    from .linux import *
