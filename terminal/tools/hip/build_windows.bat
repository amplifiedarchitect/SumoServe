@echo off
rem SumoServe's HIP (AMD) engine for Windows, and the ready-made zip setup.py downloads (sumoserve-windows-x64-hip.zip).
rem
rem   terminal\tools\hip\build_windows.bat      build sumoserve.exe + sumoserve-device.exe and package dist\sumoserve-windows-x64-hip.zip
rem   terminal\tools\hip\build_windows.bat tests also build the HIP unit tests (ctest in build-hip-win; they need an AMD GPU)
rem
rem Needs: Visual Studio 2022 (or 2019) Build Tools with the C++ workload (the linker, the CRT and the Windows SDK),
rem Python 3.10+ and git.  No admin rights and no AMD GPU: ROCm comes from AMD's TheRock Python wheels (the same
rem ROCm 10.2 nightly #325 ran on an RX 9070 XT), installed into a private venv (ROCM_VENV, ~7 GB).  CMake refuses to
rem mix cl.exe with Clang for HIP, so ROCm's clang compiles the host code too (targeting the MSVC ABI, with MSVC's
rem headers and linker from vcvars); cmake/hip_backend.cmake force-includes the CUDA->HIP shim.
rem
rem Settings (environment variables, all optional):
rem   SUMOSERVE_HIP_ARCHS     gfx1100;gfx1101;gfx1102;gfx1200;gfx1201;gfx1030;gfx1031;gfx1151 (the cards setup supports, + gfx1102; gfx1151 = Strix Halo;
rem                        gfx1031 = RX 6700 XT / 6800M, #915 #1078; drop it from the list to build the zip without it)
rem                        The release packages are built one per card family: rx9070 = gfx1200;gfx1201, rdna3 = gfx1100;gfx1101;gfx1102;gfx1151,
rem                        rdna2 (0.2.2, RX 6000: built, not tested on a real card) = gfx1030;gfx1031;gfx1032 (gfx1032 from 0.2.16, #5174); each then goes through package_engine.py --variant <name>
rem   SUMOSERVE_ROCM_VERSION  10.2.0a20260930        SUMOSERVE_ROCM_INDEX  https://nightly.repo.amd.com/rocm/whl-next/
rem   ROCM_VENV            <repo>\.rocm-win       BUILD_DIR          <repo>\build-hip-win     DIST_DIR  <repo>\dist
rem   SUMOSERVE_ROCM_KEEP      1 = use the ROCM_VENV as it is (no pip install, even when its archs differ from SUMOSERVE_HIP_ARCHS)
rem   SUMOSERVE_VISION_HIP_ARCHS  the GPU reader's archs (default: SUMOSERVE_HIP_ARCHS; about 70 MB of the zip per arch)
rem   SUMOSERVE_NO_VISION     1 = skip the two picture readers (sumoserve-vision.exe for the CPU, sumoserve-vision-hip.exe for the GPU)
rem   SUMOSERVE_NO_SPLIT      1 = skip the 2-GPU split engine (sumoserve-split-2-amd.exe)
rem   SUMOSERVE_CMAKE_EXTRA   extra cmake configure arguments (for example -DSUMOSERVE_WINDOW_MAX_T=8)
setlocal EnableDelayedExpansion
for %%I in ("%~dp0..\..\..") do set "SRC=%%~fI"
if not defined SUMOSERVE_HIP_ARCHS set "SUMOSERVE_HIP_ARCHS=gfx1100;gfx1101;gfx1102;gfx1103;gfx1150;gfx1151;gfx1200;gfx1201;gfx1030;gfx1031"
if not defined SUMOSERVE_ROCM_VERSION set "SUMOSERVE_ROCM_VERSION=10.2.0a20260930"
if not defined SUMOSERVE_ROCM_INDEX set "SUMOSERVE_ROCM_INDEX=https://nightly.repo.amd.com/rocm/whl-next/"
if not defined ROCM_VENV set "ROCM_VENV=%SRC%\.rocm-win"
if not defined BUILD_DIR set "BUILD_DIR=%SRC%\build-hip-win"
if not defined DIST_DIR set "DIST_DIR=%SRC%\dist"
set "TESTS=OFF"
if /i "%~1"=="tests" set "TESTS=ON"

rem ---- 1. ROCm (TheRock wheels: the compiler, the HIP runtime, hipBLAS/hipBLASLt/rocBLAS, a device package per arch)
set "PY="
py -3 -c "import sys" >nul 2>nul && set "PY=py -3"
if not defined PY python -c "import sys" >nul 2>nul && set "PY=python"
if not defined PY (echo Python 3.10+ is needed & exit /b 1)
if not exist "%ROCM_VENV%\Scripts\python.exe" %PY% -m venv "%ROCM_VENV%" || exit /b 1
set "EXTRAS=libraries,devel"
for %%A in (%SUMOSERVE_HIP_ARCHS:;= %) do set "EXTRAS=!EXTRAS!,device-%%A"
set "STAMP=%ROCM_VENV%\sumoserve-rocm.txt"
set "WANT=%SUMOSERVE_ROCM_VERSION% %EXTRAS%"
set "HAVE="
if exist "%STAMP%" set /p HAVE=<"%STAMP%"
if not "!HAVE!"=="!WANT!" if not "%SUMOSERVE_ROCM_KEEP%"=="1" (
  echo Installing ROCm %SUMOSERVE_ROCM_VERSION% [%EXTRAS%] into %ROCM_VENV% ...
  "%ROCM_VENV%\Scripts\python.exe" -m pip install --disable-pip-version-check --index-url "%SUMOSERVE_ROCM_INDEX%" "rocm[%EXTRAS%]==%SUMOSERVE_ROCM_VERSION%" || exit /b 1
  "%ROCM_VENV%\Scripts\rocm-sdk.exe" init || exit /b 1
  >"%STAMP%" echo !WANT!
)
for /f "delims=" %%R in ('"%ROCM_VENV%\Scripts\rocm-sdk.exe" path --root') do set "ROCM=%%R"
if not exist "%ROCM%\lib\llvm\bin\clang++.exe" (echo ROCm has no compiler in "%ROCM%" & exit /b 1)
set "ROCM_F=%ROCM:\=/%"
set "BITCODE=%ROCM_F%/lib/llvm/amdgcn/bitcode"

rem ---- 2. MSVC: the linker, the C runtime and the Windows SDK (ROCm's clang uses them)
set "VSWHERE=%ProgramFiles(x86)%\Microsoft Visual Studio\Installer\vswhere.exe"
set "VS="
if exist "%VSWHERE%" for /f "delims=" %%V in ('"%VSWHERE%" -latest -products * -requires Microsoft.VisualStudio.Component.VC.Tools.x86.x64 -property installationPath') do set "VS=%%V"
if not defined VS (echo Visual Studio Build Tools with the C++ workload are needed & exit /b 1)
call "%VS%\VC\Auxiliary\Build\vcvars64.bat" >nul || exit /b 1
set "HIP_PLATFORM=amd"
set "HIP_PATH=%ROCM%"
set "ROCM_PATH=%ROCM%"
set "PATH=%ROCM%\bin;%ROCM%\lib\llvm\bin;%PATH%"

rem ---- 3. configure + build (SUMOSERVE_PORTABLE: the CPU kernels for an AVX2 baseline, as in the NVIDIA zip)
set "BUILD_SPLIT=ON"
if "%SUMOSERVE_NO_SPLIT%"=="1" set "BUILD_SPLIT=OFF"
if not exist "%BUILD_DIR%\build.ninja" (
  cmake -G Ninja -S "%SRC%\engine" -B "%BUILD_DIR%" -DCMAKE_BUILD_TYPE=Release ^
    -DSUMOSERVE_ENABLE_HIP=ON -DSUMOSERVE_ENABLE_CUDA=OFF -DSUMOSERVE_BUILD_TESTS=%TESTS% ^
    -DSUMOSERVE_BUILD_SPLIT=%BUILD_SPLIT% ^
    -DSUMOSERVE_NATIVE_EXPERTS=ON -DSUMOSERVE_PORTABLE=ON "-DCMAKE_HIP_ARCHITECTURES=%SUMOSERVE_HIP_ARCHS%" ^
    "-DCMAKE_C_COMPILER=%ROCM_F%/lib/llvm/bin/clang.exe" "-DCMAKE_CXX_COMPILER=%ROCM_F%/lib/llvm/bin/clang++.exe" ^
    "-DCMAKE_HIP_COMPILER=%ROCM_F%/lib/llvm/bin/clang++.exe" "-DCMAKE_HIP_COMPILER_ROCM_ROOT=%ROCM_F%" ^
    "-DCMAKE_PREFIX_PATH=%ROCM_F%" "-DCMAKE_HIP_FLAGS=--rocm-path=%ROCM_F% --rocm-device-lib-path=%BITCODE%" ^
    %SUMOSERVE_CMAKE_EXTRA% || exit /b 1
)
if "%TESTS%"=="ON" (
  cmake --build "%BUILD_DIR%" || exit /b 1
) else (
  cmake --build "%BUILD_DIR%" --target sumoserve sumoserve-device || exit /b 1
  if "%BUILD_SPLIT%"=="ON" (
    findstr /c:"sumoserve-split-2" "%BUILD_DIR%\build.ninja" >nul 2>nul && (
      cmake --build "%BUILD_DIR%" --target sumoserve-split-2 || exit /b 1
    )
  )
)
set "SPLIT_ARGS="
if exist "%BUILD_DIR%\src\split\sumoserve-split-2.exe" (
  set "SPLIT_ARGS=--split-2 %BUILD_DIR%\src\split\sumoserve-split-2.exe"
)

rem ---- 3b. the picture readers (terminal/tools/vision, SumoServe's own tower): sumoserve-vision.exe on the CPU (MSVC, portable: the
rem      fallback that starts on any PC) and sumoserve-vision-hip.exe on the GPU (ROCm's clang, hipBLAS, the archs above)
set "VISION_ARGS="
if not defined SUMOSERVE_VISION_HIP_ARCHS set "SUMOSERVE_VISION_HIP_ARCHS=%SUMOSERVE_HIP_ARCHS%"
if not "%SUMOSERVE_NO_VISION%"=="1" (
  if not exist "%SRC%\build-vision-cpu-win\build.ninja" (
    cmake -G Ninja -S "%SRC%\terminal\tools\vision" -B "%SRC%\build-vision-cpu-win" -DCMAKE_BUILD_TYPE=Release ^
      -DSUMOSERVE_VISION_CUDA=OFF -DSUMOSERVE_PORTABLE=ON -DCMAKE_C_COMPILER=cl -DCMAKE_CXX_COMPILER=cl || exit /b 1
  )
  cmake --build "%SRC%\build-vision-cpu-win" --target sumoserve-vision || exit /b 1
  if not exist "%SRC%\build-vision-hip-win\build.ninja" (
    cmake -G Ninja -S "%SRC%\terminal\tools\vision" -B "%SRC%\build-vision-hip-win" -DCMAKE_BUILD_TYPE=Release ^
      -DSUMOSERVE_VISION_HIP=ON "-DSUMOSERVE_VISION_HIP_ARCHS=%SUMOSERVE_VISION_HIP_ARCHS%" -DSUMOSERVE_PORTABLE=ON ^
      "-DCMAKE_CXX_FLAGS=--rocm-path=%ROCM_F% --rocm-device-lib-path=%BITCODE%" ^
      "-DCMAKE_C_COMPILER=%ROCM_F%/lib/llvm/bin/clang.exe" "-DCMAKE_CXX_COMPILER=%ROCM_F%/lib/llvm/bin/clang++.exe" ^
      "-DCMAKE_HIP_COMPILER=%ROCM_F%/lib/llvm/bin/clang++.exe" "-DCMAKE_HIP_COMPILER_ROCM_ROOT=%ROCM_F%" ^
      "-DCMAKE_PREFIX_PATH=%ROCM_F%" "-DCMAKE_HIP_FLAGS=--rocm-path=%ROCM_F% --rocm-device-lib-path=%BITCODE%" || exit /b 1
  )
  cmake --build "%SRC%\build-vision-hip-win" --target sumoserve-vision || exit /b 1
  set "VISION_ARGS=--vision-cpu %SRC%\build-vision-cpu-win\bin\sumoserve-vision.exe --vision-hip %SRC%\build-vision-hip-win\bin\sumoserve-vision-hip.exe"
)

rem ---- 4. the zip: the programs, the ROCm DLLs they load (+ rocBLAS/hipBLASLt kernels for these archs), licenses
"%ROCM_VENV%\Scripts\python.exe" "%SRC%\terminal\tools\hip\package_windows.py" --build "%BUILD_DIR%" --rocm "%ROCM%" ^
  --archs "%SUMOSERVE_HIP_ARCHS%" --rocm-version "%SUMOSERVE_ROCM_VERSION%" --out "%DIST_DIR%" !VISION_ARGS! !SPLIT_ARGS! || exit /b 1
echo.
echo Done: %DIST_DIR%\sumoserve-windows-x64-hip.zip
endlocal
