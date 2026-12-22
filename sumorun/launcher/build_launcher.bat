@echo off
rem Builds SumoServe.exe into ..\..\build\launcher (MSVC, the Python headers and import library of build\runtime).
setlocal
set "HERE=%~dp0"
set "OUT=%HERE%..\..\build\launcher"
set "PY=%HERE%..\..\build\runtime"
call "C:\Program Files (x86)\Microsoft Visual Studio\18\BuildTools\VC\Auxiliary\Build\vcvars64.bat" >nul || exit /b 9
if not exist "%OUT%" mkdir "%OUT%"
cd /d "%HERE%"
rc /nologo /fo "%OUT%\launcher.res" launcher.rc || exit /b 1
cl /nologo /O2 /W3 /MT /DUNICODE /D_UNICODE /I "%PY%\include" launcher.c "%OUT%\launcher.res" /Fo"%OUT%\\" ^
  /Fe"%OUT%\SumoServe.exe" /link /SUBSYSTEM:WINDOWS /LIBPATH:"%PY%\libs" python312.lib shell32.lib user32.lib ^
  delayimp.lib /DELAYLOAD:python312.dll || exit /b 2
echo built "%OUT%\SumoServe.exe"
