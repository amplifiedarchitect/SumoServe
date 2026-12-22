/* SumoServe.exe: the app the Start menu and the desktop icon open. It runs Python from the runtime folder beside it on
   app\sumorun_main.py, as a Windows program (no console window). Python is loaded from runtime\ (delay-loaded after
   SetDllDirectoryW), so the folder holds only this file, runtime\, app\, server\, engine\, assets\ and licenses\.
   Copyright Efficiency Solutions LLC. Licensed under the PolyForm Shield License 1.0.0 (see LICENSE.md).
   Required Notice: Copyright Efficiency Solutions LLC (https://amplifiedarchitect.com/sumo) */
#define WIN32_LEAN_AND_MEAN
#include <windows.h>
#include <shellapi.h>
#include <wchar.h>
#define PY_SSIZE_T_CLEAN
#include <Python.h>

static void fail(const wchar_t *what, PyStatus st) {
    wchar_t msg[1024];
    swprintf(msg, 1024, L"SumoServe could not start (%s).\n\n%S\n\nReinstalling SumoServe fixes a damaged install.",
             what, st.err_msg ? st.err_msg : "unknown error");
    MessageBoxW(NULL, msg, L"SumoServe", MB_ICONERROR | MB_OK);
}

int WINAPI wWinMain(HINSTANCE inst, HINSTANCE prev, PWSTR cmdline, int show) {
    wchar_t exe[MAX_PATH], dir[MAX_PATH], home[MAX_PATH], script[MAX_PATH];
    (void)inst; (void)prev; (void)cmdline; (void)show;
    if (!GetModuleFileNameW(NULL, exe, MAX_PATH)) return 1;
    wcscpy_s(dir, MAX_PATH, exe);
    wchar_t *slash = wcsrchr(dir, L'\\');
    if (slash) *slash = 0;
    swprintf(home, MAX_PATH, L"%s\\runtime", dir);
    swprintf(script, MAX_PATH, L"%s\\app\\sumorun_main.py", dir);
    SetDllDirectoryW(home);                       /* python3xx.dll and its DLLs */

    PyConfig config;
    PyConfig_InitPythonConfig(&config);
    config.parse_argv = 0;                        /* our arguments (--background, --stop) are the app's, not Python's */
    config.use_environment = 0;                   /* PYTHONPATH and friends of the PC never change the app */
    config.user_site_directory = 0;
    config.write_bytecode = 0;                    /* the install folder stays as installed */
    PyStatus st = PyConfig_SetString(&config, &config.home, home);
    if (!PyStatus_Exception(st)) st = PyConfig_SetString(&config, &config.program_name, exe);
    if (!PyStatus_Exception(st)) st = PyConfig_SetString(&config, &config.run_filename, script);
    int argc = 0;
    wchar_t **argv = CommandLineToArgvW(GetCommandLineW(), &argc);
    if (!PyStatus_Exception(st) && argv) st = PyConfig_SetArgv(&config, argc, argv);
    if (!PyStatus_Exception(st)) st = Py_InitializeFromConfig(&config);
    PyConfig_Clear(&config);
    if (argv) LocalFree(argv);
    if (PyStatus_Exception(st)) { fail(L"Python", st); return 1; }
    return Py_RunMain();
}
