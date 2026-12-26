/* SumoServe on macOS and Linux: the app a person opens. It runs app/sumorun_main.py in this very process with the Python in
   the runtime folder, so the system shows SumoServe and not Python. launcher.c is the Windows one.
   Copyright Efficiency Solutions LLC. Licensed under the PolyForm Shield License 1.0.0 (see LICENSE.md).
   Required Notice: Copyright Efficiency Solutions LLC (https://amplifiedarchitect.com/sumo) */
#define PY_SSIZE_T_CLEAN
#include <Python.h>
#include <limits.h>
#include <stdlib.h>
#include <string.h>
#ifdef __APPLE__
#include <mach-o/dyld.h>
#define FILES "/../Resources"                     /* this program is SumoServe.app/Contents/MacOS/SumoServe */
#else
#define FILES ""
#endif

static int own_path(char out[PATH_MAX]) {
#ifdef __APPLE__
    char raw[PATH_MAX];
    uint32_t size = sizeof raw;
    return _NSGetExecutablePath(raw, &size) == 0 && realpath(raw, out) != NULL;
#else
    return realpath("/proc/self/exe", out) != NULL;
#endif
}

int main(int argc, char **argv) {
    char exe[PATH_MAX], dir[PATH_MAX], home[PATH_MAX + 32], script[PATH_MAX + 32];
    if (!own_path(exe)) return 1;
    strcpy(dir, exe);
    *strrchr(dir, '/') = 0;
    snprintf(home, sizeof home, "%s" FILES "/runtime", dir);
    snprintf(script, sizeof script, "%s" FILES "/app/sumorun_main.py", dir);

    PyConfig config;
    PyConfig_InitPythonConfig(&config);
    config.parse_argv = 0;                        /* our arguments (--background, --stop) are the app's, not Python's */
    config.use_environment = 0;                   /* the person's PYTHONPATH never changes the app */
    config.user_site_directory = 0;
    config.write_bytecode = 0;                    /* the app stays as installed, and its signature whole */
    PyStatus st = PyConfig_SetBytesString(&config, &config.home, home);
    if (!PyStatus_Exception(st)) st = PyConfig_SetBytesString(&config, &config.program_name, exe);
    if (!PyStatus_Exception(st)) st = PyConfig_SetBytesString(&config, &config.run_filename, script);
    if (!PyStatus_Exception(st)) st = PyConfig_SetBytesArgv(&config, argc, argv);
    if (!PyStatus_Exception(st)) st = Py_InitializeFromConfig(&config);
    PyConfig_Clear(&config);
    if (PyStatus_Exception(st)) {
        fprintf(stderr, "SumoServe could not start Python: %s\n", st.err_msg ? st.err_msg : "unknown error");
        return 1;
    }
    return Py_RunMain();
}
