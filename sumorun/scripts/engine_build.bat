@echo off
rem SumoServe engine build: D:\sumo-serve\engine into D:\sumo-serve\build\engine, and the picture reader into build\vision.
rem Flags = the TurboQuant test build's (CUDA 13.3 at D:\sumo-serve-tools\cuda13, Ninja,
rem the Qwen4 q4_lite geometry), plus SUMOSERVE_PORTABLE=ON (AVX2 baseline, static MSVC runtime: runs on other PCs).
rem GPU code for RTX 20 / 30 / 40 / 50 (sm_75, 86, 89, 120; set SUMORUN_CUDA_ARCHS to override, e.g. 86 for a quick
rem build for this PC only). Downloads nothing: OpenMP / KleidiAI fetches off; the source has no tests\CMakeLists.txt.
rem A second argument "cuda12" builds the engine for older cards (GTX 10 series sm_61, Volta sm_70) into
rem build\engine-cuda12: CUDA 13 dropped them, so it uses CUDA 12.9 (D:\sumo-serve-tools\cuda12, NVIDIA's redist
rem archives) with the VS 2022 compiler (14.44, the newest CUDA 12.9 accepts) and the engine's SUMOSERVE_EXPERIMENTAL_SM60.
rem A second argument "fn" builds the engine for Qwen3.8-Flash-Next into build\engine-fn (CUDA 13, the engine's default
rem flash_next geometry: the kernels are compiled for one model shape, so each family needs its own engine).
rem "fn" also builds the other families (Qwen3.6, Ornith-1.5, Hy4-Flash GGUF in sumoserve.exe; sumoserve-inkling, sumoserve-ling32,
rem sumoserve-hy4). "fn12" is the same with CUDA 12.9 for GTX 10 / Volta, into build\engine-fn-cuda12. Run "configure" first
rem when a tree was configured before these flags.
rem SUMORUN_JOBS sets the build's jobs (default 8).
rem A second argument "nc" builds NemoChonk-Nano-95B-A7B's engine into build\engine-nc: its own CMake project
rem (engine\src\nemochonk, target ncx), copied as sumoserve-engine-nemochonk.exe; CUDA 13 only (RTX 20 and newer).
rem A second argument "gl" builds Muse Glimmer 1.5 30B's engine into build\engine-gl the same way (engine\src\glimmer,
rem copied as sumoserve-engine-glimmer.exe); "gl12" is the same with CUDA 12.9 for GTX 10 / Volta. "test" builds and runs
rem its own tests (synthetic, no model).
rem  engine_build.bat configure | build | vision | parity | test  [cuda12 | fn | nc | gl | gl12]
setlocal EnableDelayedExpansion
rem The repo folder, whole (D:\sumo-serve): a build folder CMake configured in another source folder is configured
rem again here before it builds (:fresh), never left pointing at the old one.
for %%I in ("%~dp0..\..") do set "ROOT=%%~fI"
set "SRC=%ROOT%\engine"
set "OUT=%ROOT%\build"
set "ROOTF=%ROOT:\=/%"
set "GEOMETRY=-DSUMOSERVE_GEOMETRY=q4_lite"
if "%SUMORUN_JOBS%"=="" set "SUMORUN_JOBS=8"
rem The Flash-Next shape (fn, fn12) is the build every other family runs on, so sumoserve.exe
rem carries Flash-Next, Qwen3.6, Ornith-1.5 and Hy4-Flash GGUF; sumoserve-inkling, sumoserve-ling32 and sumoserve-hy4 are their own programs.
set "FAMILIES="
set "FAMTARGETS="
set "FAMFLAGS=-DSUMOSERVE_BUILD_HY4_FLASH=ON -DSUMOSERVE_BUILD_HY4=ON -DSUMOSERVE_BUILD_LING32=ON -DLING32_CUDA=ON -DLING32_VENDORED_ZSTD=ON"
if /i "%2"=="intel" goto :intel
if /i "%2"=="amd" goto :amd
if /i "%2"=="fn12" (
  set "ENG=engine-fn-cuda12"
  set "CUDA=D:\sumo-serve-tools\cuda12"
  set "VCVER=-vcvars_ver=14.44"
  set "EXTRA=-DSUMOSERVE_EXPERIMENTAL_SM60=ON"
  set "GEOMETRY="
  set "FAMILIES=!FAMFLAGS!"
  set "FAMTARGETS=sumoserve-inkling sumoserve-ling32 sumoserve-hy4"
  if "%SUMORUN_CUDA_ARCHS%"=="" set "SUMORUN_CUDA_ARCHS=61-real;70"
) else if /i "%2"=="cuda12" (
  set "ENG=engine-cuda12"
  set "CUDA=D:\sumo-serve-tools\cuda12"
  set "VCVER=-vcvars_ver=14.44"
  set "EXTRA=-DSUMOSERVE_EXPERIMENTAL_SM60=ON"
  if "%SUMORUN_CUDA_ARCHS%"=="" set "SUMORUN_CUDA_ARCHS=61-real;70"
) else if /i "%2"=="gl12" (
  set "ENG=engine-gl-cuda12"
  set "CUDA=D:\sumo-serve-tools\cuda12"
  set "VCVER=-vcvars_ver=14.44"
  set "EXTRA="
  if "%SUMORUN_CUDA_ARCHS%"=="" set "SUMORUN_CUDA_ARCHS=61-real;70"
) else if /i "%2"=="gl" (
  set "ENG=engine-gl"
  set "CUDA=D:\sumo-serve-tools\cuda13"
  set "VCVER="
  set "EXTRA="
  if "%SUMORUN_CUDA_ARCHS%"=="" set "SUMORUN_CUDA_ARCHS=75-real;86-real;89-real;120a"
) else if /i "%2"=="nc" (
  set "ENG=engine-nc"
  set "CUDA=D:\sumo-serve-tools\cuda13"
  set "VCVER="
  set "EXTRA="
  if "%SUMORUN_CUDA_ARCHS%"=="" set "SUMORUN_CUDA_ARCHS=75-real;86-real;89-real;120a"
) else if /i "%2"=="fn" (
  set "ENG=engine-fn"
  set "CUDA=D:\sumo-serve-tools\cuda13"
  set "VCVER="
  set "EXTRA="
  set "GEOMETRY="
  set "FAMILIES=!FAMFLAGS!"
  set "FAMTARGETS=sumoserve-inkling sumoserve-ling32 sumoserve-hy4"
  if "%SUMORUN_CUDA_ARCHS%"=="" set "SUMORUN_CUDA_ARCHS=75-real;86-real;89-real;120"
) else (
  set "ENG=engine"
  set "CUDA=D:\sumo-serve-tools\cuda13"
  set "VCVER="
  set "EXTRA="
  if "%SUMORUN_CUDA_ARCHS%"=="" set "SUMORUN_CUDA_ARCHS=75-real;86-real;89-real;120"
)
call "C:\Program Files (x86)\Microsoft Visual Studio\18\BuildTools\VC\Auxiliary\Build\vcvars64.bat" %VCVER% >nul || exit /b 9
set "PATH=%CUDA%\bin;%CUDA%\bin\x64;%PATH%"
set "CUDA_PATH=%CUDA%"
set "CUDAF=%CUDA:\=/%"
if /i "%2"=="nc" goto :nc
if /i "%2"=="gl" goto :gl
if /i "%2"=="gl12" goto :gl
if /i "%1"=="configure" (
  call :fresh "%OUT%\%ENG%" "%ROOTF%/engine"
  cmake -S "%SRC%" -B "%OUT%\%ENG%" -G Ninja -DCMAKE_BUILD_TYPE=Release ^
    -DSUMOSERVE_ENABLE_CUDA=ON -DSUMOSERVE_NATIVE_EXPERTS=ON -DSUMOSERVE_BUILD_TESTS=ON -DSUMOSERVE_PORTABLE=ON ^
    -DGGML_OPENMP_FETCH=OFF -DGGML_CPU_KLEIDIAI=OFF ^
    "-DCMAKE_CUDA_ARCHITECTURES=%SUMORUN_CUDA_ARCHS%" "-DLING32_CUDA_ARCH=%SUMORUN_CUDA_ARCHS%" %GEOMETRY% %EXTRA% %FAMILIES% ^
    -DCMAKE_CUDA_COMPILER=%CUDAF%/bin/nvcc.exe -DCUDAToolkit_ROOT=%CUDAF%
  exit /b !ERRORLEVEL!
)
if /i "%1"=="build" (
  call :fresh "%OUT%\%ENG%" "%ROOTF%/engine"
  if not exist "%OUT%\%ENG%\CMakeCache.txt" (call "%~f0" configure %2 || exit /b 1)
  cmake --build "%OUT%\%ENG%" --target sumoserve %FAMTARGETS% kv_q4_parity kv_hybrid_parity kv_q8_parity kv_stream_parity kv_window_parity -j %SUMORUN_JOBS%
  if errorlevel 1 exit /b 1
  call :stamp "%OUT%\%ENG%"
  exit /b 0
)
if /i "%1"=="vision" (
  call :fresh "%OUT%\vision" "%ROOTF%/terminal/tools/vision"
  cmake -S "%SRC%\..\terminal\tools\vision" -B "%OUT%\vision" -G Ninja -DCMAKE_BUILD_TYPE=Release -DSUMOSERVE_PORTABLE=ON || exit /b 1
  cmake --build "%OUT%\vision" -j 8
  if errorlevel 1 exit /b 1
  call :stamp "%OUT%\vision"
  exit /b 0
)
if /i "%1"=="parity" (
  rem the GPU parity tests (synthetic, no model); all run; any failure fails the step
  set FAIL=0
  for %%T in (kv_q4_parity kv_hybrid_parity kv_q8_parity kv_stream_parity kv_window_parity) do (
    echo ==== %%T
    "%OUT%\%ENG%\%%T.exe"
    if errorlevel 1 (echo ==== %%T FAILED & set FAIL=1) else (echo ==== %%T passed)
  )
  if "!FAIL!"=="1" exit /b 1
  exit /b 0
)
echo usage: engine_build.bat configure^|build^|vision^|parity [cuda12^|fn^|nc^|gl^|gl12^|intel^|amd]
exit /b 2

:intel
rem Qwen4 on Intel Arc B-series cards: engine-intel\sycl, Intel's compiler and ocloc in D:\sumo-serve-tools\oneapi (conda packages
rem dpcpp_win-64 and ocloc 2026.2 from Intel, level-zero-devel from conda-forge; nothing installed in Windows). The cards' own code is made
rem here, at the link: 10 minutes and up to 12 GB of RAM.
set "ENG=engine-intel"
set "ONE=D:\sumo-serve-tools\oneapi"
call "C:\Program Files (x86)\Microsoft Visual Studio\18\BuildTools\VC\Auxiliary\Build\vcvars64.bat" -vcvars_ver=14.44 >nul || exit /b 9
set "PATH=%ONE%\Library\bin;%ONE%\Library\bin\compiler;%ONE%\bin;%ONE%;%PATH%"
set "INCLUDE=%ONE%\Library\include;%INCLUDE%"
set "LIB=%ONE%\Library\lib;%LIB%"
set "CMPLR_ROOT=%ONE%\Library"
if /i "%1"=="configure" (
  call :fresh "%OUT%\%ENG%" "%ROOTF%/engine-intel/sycl"
  cmake -S "%ROOT%\engine-intel\sycl" -B "%OUT%\%ENG%" -G Ninja -DCMAKE_BUILD_TYPE=Release -DCMAKE_C_COMPILER=icx -DCMAKE_CXX_COMPILER=icx ^
    -DSUMOSERVE_SYCL_PARITY=OFF -DSUMOSERVE_SYCL_AOT=bmg-g31,bmg-g21 %GEOMETRY% -DSUMOSERVE_WINDOW_MAX_T=128
  exit /b !ERRORLEVEL!
)
if /i "%1"=="build" (
  call :fresh "%OUT%\%ENG%" "%ROOTF%/engine-intel/sycl"
  if not exist "%OUT%\%ENG%\CMakeCache.txt" (call "%~f0" configure intel || exit /b 1)
  cmake --build "%OUT%\%ENG%" --target sumoserve -j %SUMORUN_JOBS%
  if errorlevel 1 exit /b 1
  call :stamp "%OUT%\%ENG%"
  exit /b 0
)
echo usage: engine_build.bat configure^|build intel
exit /b 2

:amd
rem Qwen4 on AMD Radeon RX 6000, 7000 and 9000 cards: engine-amd, with AMD's own compiler from the ROCm wheels in
rem D:\sumo-serve-tools\rocm-win (rocm-sdk, nothing installed in Windows). CMake takes no cl.exe beside Clang for HIP, so AMD's
rem clang compiles the host code too, with Microsoft's headers and linker.
set "ENG=engine-amd"
for /f "delims=" %%R in ('D:\sumo-serve-tools\rocm-win\Scripts\rocm-sdk.exe path --root') do set "ROCM=%%R"
if not exist "%ROCM%\lib\llvm\bin\clang++.exe" (echo AMD's compiler is not in D:\sumo-serve-tools\rocm-win & exit /b 9)
set "ROCMF=%ROCM:\=/%"
call "C:\Program Files (x86)\Microsoft Visual Studio\18\BuildTools\VC\Auxiliary\Build\vcvars64.bat" -vcvars_ver=14.44 >nul || exit /b 9
set "HIP_PLATFORM=amd"
set "HIP_PATH=%ROCM%"
set "ROCM_PATH=%ROCM%"
set "PATH=%ROCM%\bin;%ROCM%\lib\llvm\bin;%PATH%"
if /i "%1"=="configure" (
  call :fresh "%OUT%\%ENG%" "%ROOTF%/engine-amd"
  cmake -S "%ROOT%\engine-amd" -B "%OUT%\%ENG%" -G Ninja -DCMAKE_BUILD_TYPE=Release ^
    -DSUMOSERVE_ENABLE_HIP=ON -DSUMOSERVE_ENABLE_CUDA=OFF -DSUMOSERVE_BUILD_TESTS=OFF -DSUMOSERVE_BUILD_SPLIT=OFF ^
    -DSUMOSERVE_NATIVE_EXPERTS=ON -DSUMOSERVE_PORTABLE=ON %GEOMETRY% ^
    "-DCMAKE_HIP_ARCHITECTURES=gfx1200;gfx1201;gfx1100;gfx1101;gfx1102;gfx1030;gfx1031;gfx1032" ^
    "-DCMAKE_C_COMPILER=%ROCMF%/lib/llvm/bin/clang.exe" "-DCMAKE_CXX_COMPILER=%ROCMF%/lib/llvm/bin/clang++.exe" ^
    "-DCMAKE_HIP_COMPILER=%ROCMF%/lib/llvm/bin/clang++.exe" "-DCMAKE_HIP_COMPILER_ROCM_ROOT=%ROCMF%" "-DCMAKE_PREFIX_PATH=%ROCMF%" ^
    "-DCMAKE_HIP_FLAGS=--rocm-path=%ROCMF% --rocm-device-lib-path=%ROCMF%/lib/llvm/amdgcn/bitcode"
  exit /b !ERRORLEVEL!
)
if /i "%1"=="build" (
  call :fresh "%OUT%\%ENG%" "%ROOTF%/engine-amd"
  if not exist "%OUT%\%ENG%\CMakeCache.txt" (call "%~f0" configure amd || exit /b 1)
  cmake --build "%OUT%\%ENG%" --target sumoserve sumoserve-device -j %SUMORUN_JOBS%
  if errorlevel 1 exit /b 1
  call :stamp "%OUT%\%ENG%"
  exit /b 0
)
echo usage: engine_build.bat configure^|build amd
exit /b 2

:nc
rem NemoChonk: the standalone engine\src\nemochonk project; static MSVC runtime as the other engines (runs on other
rem PCs), the CUDA runtime as a DLL beside it (the project links it shared on MSVC). CUDA 13's headers need MSVC's
rem standard preprocessor (/Zc:preprocessor), which the project does not set itself.
if /i "%1"=="configure" (
  call :fresh "%OUT%\%ENG%" "%ROOTF%/engine/src/nemochonk"
  cmake -S "%SRC%\src\nemochonk" -B "%OUT%\%ENG%" -G Ninja -DCMAKE_BUILD_TYPE=Release ^
    -DCMAKE_POLICY_DEFAULT_CMP0091=NEW -DCMAKE_MSVC_RUNTIME_LIBRARY=MultiThreaded -DNCX_FLEET_RPATH=OFF ^
    "-DCMAKE_CUDA_FLAGS=-Xcompiler=/Zc:preprocessor" ^
    "-DCMAKE_CUDA_ARCHITECTURES=%SUMORUN_CUDA_ARCHS%" ^
    -DCMAKE_CUDA_COMPILER=%CUDAF%/bin/nvcc.exe -DCUDAToolkit_ROOT=%CUDAF%
  exit /b !ERRORLEVEL!
)
if /i "%1"=="build" (
  call :fresh "%OUT%\%ENG%" "%ROOTF%/engine/src/nemochonk"
  if not exist "%OUT%\%ENG%\CMakeCache.txt" (call "%~f0" configure nc || exit /b 1)
  cmake --build "%OUT%\%ENG%" --target ncx -j %SUMORUN_JOBS%
  if errorlevel 1 exit /b 1
  copy /y "%OUT%\%ENG%\ncx.exe" "%OUT%\%ENG%\sumoserve-engine-nemochonk.exe" >nul || exit /b 1
  call :stamp "%OUT%\%ENG%"
  exit /b 0
)
echo usage: engine_build.bat configure^|build nc
exit /b 2

:gl
rem Muse Glimmer: the standalone engine\src\glimmer project, with NemoChonk's compiler and runtime settings (above).
if /i "%1"=="configure" (
  call :fresh "%OUT%\%ENG%" "%ROOTF%/engine/src/glimmer"
  cmake -S "%SRC%\src\glimmer" -B "%OUT%\%ENG%" -G Ninja -DCMAKE_BUILD_TYPE=Release -DSUMOSERVE_BUILD_TESTS=ON ^
    -DCMAKE_POLICY_DEFAULT_CMP0091=NEW -DCMAKE_MSVC_RUNTIME_LIBRARY=MultiThreaded ^
    "-DCMAKE_CUDA_FLAGS=-Xcompiler=/Zc:preprocessor" ^
    "-DCMAKE_CUDA_ARCHITECTURES=%SUMORUN_CUDA_ARCHS%" ^
    -DCMAKE_CUDA_COMPILER=%CUDAF%/bin/nvcc.exe -DCUDAToolkit_ROOT=%CUDAF%
  exit /b !ERRORLEVEL!
)
if /i "%1"=="build" (
  call :fresh "%OUT%\%ENG%" "%ROOTF%/engine/src/glimmer"
  if not exist "%OUT%\%ENG%\CMakeCache.txt" (call "%~f0" configure %2 || exit /b 1)
  cmake --build "%OUT%\%ENG%" --target sumoserve-glimmer -j %SUMORUN_JOBS%
  if errorlevel 1 exit /b 1
  copy /y "%OUT%\%ENG%\sumoserve-glimmer.exe" "%OUT%\%ENG%\sumoserve-engine-glimmer.exe" >nul || exit /b 1
  call :stamp "%OUT%\%ENG%"
  exit /b 0
)
if /i "%1"=="test" (
  cmake --build "%OUT%\%ENG%" --target glimmer_protocol_tests glimmer_unit_tests -j %SUMORUN_JOBS% || exit /b 1
  "%OUT%\%ENG%\glimmer_protocol_tests.exe" || exit /b 1
  "%OUT%\%ENG%\glimmer_unit_tests.exe"
  exit /b !ERRORLEVEL!
)
echo usage: engine_build.bat configure^|build^|test gl^|gl12
exit /b 2

:fresh
rem %1 = a build folder, %2 = its source folder as CMake writes it (D:/sumo-serve/engine). A cache made for another
rem source folder is removed with its CMakeFiles, so the next configure makes it again for this one.
if not exist "%~1\CMakeCache.txt" exit /b 0
findstr /i /l /c:"CMAKE_HOME_DIRECTORY:INTERNAL=%~2" "%~1\CMakeCache.txt" >nul && exit /b 0
echo %~1 was configured for another folder: configuring it again for %~2
del /q "%~1\CMakeCache.txt"
if exist "%~1\CMakeFiles" rmdir /s /q "%~1\CMakeFiles"
exit /b 0

:stamp
rem SOURCE-COMMIT.txt in the build folder: the repository's commit this build was made from (the release's
rem file list names it, release_files.py). Read from .git, as Windows has no git here: HEAD's branch file, else
rem packed-refs.
set "SRCREF=" & set "SRCCOMMIT="
for /f "usebackq tokens=2" %%R in ("%ROOT%\.git\HEAD") do set "SRCREF=%%R"
if defined SRCREF (
  set "REFFILE=%ROOT%\.git\!SRCREF:/=\!"
  if exist "!REFFILE!" for /f "usebackq" %%C in ("!REFFILE!") do set "SRCCOMMIT=%%C"
  if not defined SRCCOMMIT for /f "usebackq tokens=1,2" %%C in ("%ROOT%\.git\packed-refs") do if "%%D"=="!SRCREF!" set "SRCCOMMIT=%%C"
) else (
  for /f "usebackq" %%C in ("%ROOT%\.git\HEAD") do set "SRCCOMMIT=%%C"
)
> "%~1\SOURCE-COMMIT.txt" echo !SRCCOMMIT!
exit /b 0
