# cmake/sumoserve_geometry.cmake - choose the model shape the kernels are compiled for (include/sumoserve/core/geometry.hpp).
#
#   -DSUMOSERVE_GEOMETRY=<name>        include/sumoserve/core/geometries/<name>.hpp   (default: flash_next)
#   -DSUMOSERVE_GEOMETRY_FILE=<path>   any geometry header, for a shape that is not in the tree yet (day one of a new model)
#
# With neither set (or SUMOSERVE_GEOMETRY=flash_next) nothing is added: no include directory, no definition, so the compile
# commands are the ones the build had before shapes were selectable.  Otherwise a one-line header
# <build>/sumoserve_geometry/sumoserve/core/geometry_selected.hpp names the chosen file and its directory goes first on the include
# path (geometry.hpp picks it up with __has_include).  Included by CMakeLists.txt, metal/CMakeLists.txt and sycl/CMakeLists.txt
# before any target is declared.
set(SUMOSERVE_GEOMETRY "flash_next" CACHE STRING "model shape the kernels are compiled for: a header in include/sumoserve/core/geometries")
set(SUMOSERVE_GEOMETRY_FILE "" CACHE FILEPATH "a geometry header outside the tree (overrides SUMOSERVE_GEOMETRY)")

get_filename_component(_sumoserve_geo_root "${CMAKE_CURRENT_LIST_DIR}/.." ABSOLUTE)
set(_sumoserve_geo_dir "${_sumoserve_geo_root}/include/sumoserve/core/geometries")
file(GLOB _sumoserve_geo_all RELATIVE "${_sumoserve_geo_dir}" "${_sumoserve_geo_dir}/*.hpp")
string(REGEX REPLACE "\.hpp" "" _sumoserve_geo_names "${_sumoserve_geo_all}")
list(SORT _sumoserve_geo_names)

set(_sumoserve_geo_header "")
if(SUMOSERVE_GEOMETRY_FILE)
  if(NOT EXISTS "${SUMOSERVE_GEOMETRY_FILE}")
    message(FATAL_ERROR "SUMOSERVE_GEOMETRY_FILE=${SUMOSERVE_GEOMETRY_FILE} does not exist")
  endif()
  get_filename_component(_sumoserve_geo_header "${SUMOSERVE_GEOMETRY_FILE}" ABSOLUTE)
  get_filename_component(_sumoserve_geo_label "${SUMOSERVE_GEOMETRY_FILE}" NAME_WE)
elseif(NOT SUMOSERVE_GEOMETRY STREQUAL "flash_next")
  if(NOT EXISTS "${_sumoserve_geo_dir}/${SUMOSERVE_GEOMETRY}.hpp")
    string(REPLACE ";" ", " _sumoserve_geo_list "${_sumoserve_geo_names}")
    message(FATAL_ERROR "SUMOSERVE_GEOMETRY=${SUMOSERVE_GEOMETRY}: no include/sumoserve/core/geometries/${SUMOSERVE_GEOMETRY}.hpp (have: ${_sumoserve_geo_list})")
  endif()
  set(_sumoserve_geo_header "${_sumoserve_geo_dir}/${SUMOSERVE_GEOMETRY}.hpp")
  set(_sumoserve_geo_label "${SUMOSERVE_GEOMETRY}")
endif()

# Qwen4-35B-A3B geometry fence (SUMOSERVE_Q4_LITE=1): defined ONLY when SUMOSERVE_GEOMETRY=q4_lite (and not
# SUMOSERVE_GEOMETRY_FILE), so mature SUMOSERVE_GEOMETRY=flash_next (Qwen3.8-Flash-Next) compiles identically to v0.2.46
# with zero functional changes when shared core/program/prefill/CUDA files carry Qwen4 v0.2.47+ paths.
if(NOT SUMOSERVE_GEOMETRY_FILE AND SUMOSERVE_GEOMETRY STREQUAL "q4_lite")
  add_compile_definitions(SUMOSERVE_Q4_LITE=1)
endif()

# The looped-core adapter (--loop-adapter, the owner's Qwen4-35B-A3B-Loop.safetensors, community #7673) is compiled into the q4_lite shape only:
# every other build (Flash-Next, Qwen3.6, Ling, Hy4, Inkling, SYCL ...) compiles the text it had before the adapter (SUMOSERVE_WITH_LOOP undefined).
set(SUMOSERVE_WITH_LOOP_BUILD OFF)
if(NOT SUMOSERVE_GEOMETRY_FILE AND SUMOSERVE_GEOMETRY STREQUAL "q4_lite")
  set(SUMOSERVE_WITH_LOOP_BUILD ON)
  add_compile_definitions(SUMOSERVE_WITH_LOOP=1)
  message(STATUS "sumoserve: looped-core adapter compiled in (SUMOSERVE_WITH_LOOP)")
endif()

# The Qwen4-35B-A3B decode / prefill speed-ups (include/sumoserve/core/q4_opt.hpp, ported from alesha-pro/SumoServe qwen4-opt): the q4_lite shape only,
# every other build compiles the text it had before (SUMOSERVE_Q4_OPT undefined).  SUMOSERVE_Q4_OPT=0 in the environment switches them off at run time.
# Enabled on CUDA and HIP builds.  On HIP the macro is there only for the SUMOSERVE_RDNA23 cards: q4_opt_enabled() is rdna23_active() there (an RX 7900 XT /
# RX 6700 XT with SUMOSERVE_RDNA23=1), and the compile-time-only 2048-wide reads (native_bf16.cu, verify_kernels.cu) ask it through their `fast` bits, so
# every other AMD card runs the text a build without the macro ran (0.1.75.1).  Metal / SYCL / CPU-only q4_lite builds keep it off
# (native_router.cu is CUDA/HIP-only: a Metal q4_lite build with the macro on failed to link, found by the final pass on 507f1b34b2).
if(NOT SUMOSERVE_GEOMETRY_FILE AND SUMOSERVE_GEOMETRY STREQUAL "q4_lite" AND (SUMOSERVE_ENABLE_CUDA OR SUMOSERVE_ENABLE_HIP))
  add_compile_definitions(SUMOSERVE_Q4_OPT=1)
endif()
# SpecMoEOff++ PLE batch reads (PleTable::issue_batch_raw / collect_batch_raw, the 256-row stack path of PleReader::issue): the q4_lite shape only,
# on every backend.  Every other build (Flash-Next, Hy4-Flash GGUF, Ling, Inkling ...) compiles ngram.cpp, ngram.hpp and ple_reader.cpp as they were
# before (SUMOSERVE_Q4_PLE_BATCH_BUILD undefined: PleReader keeps its 64-row stack path).
if(NOT SUMOSERVE_GEOMETRY_FILE AND SUMOSERVE_GEOMETRY STREQUAL "q4_lite")
  add_compile_definitions(SUMOSERVE_Q4_PLE_BATCH_BUILD=1)
endif()
# Strix Halo (owner/gpu-strixhalo-q4): -DSUMOSERVE_HALO_Q4_BUILD=ON lets q4_opt_enabled() ask the Strix Halo switch (include/sumoserve/core/halo_q4.hpp) on a HIP q4_lite build
# (SUMOSERVE_Q4_OPT itself is already defined for every HIP q4_lite build above).  OFF by default: every build without it compiles the text it had.  With it ON nothing
# changes at run time either until SUMOSERVE_HALO_Q4=1 is set on a Strix Halo (gfx1151, 40 CUs, integrated); every other card refuses the switch, and the
# compile-time-only 2048-wide reads of native_bf16.cu / verify_kernels.cu stay off on it (the fast bit comes from q4_opt_enabled()).
option(SUMOSERVE_HALO_Q4_BUILD "HIP q4_lite: compile the Strix Halo (gfx1151) Qwen4 speed paths (run-time switch SUMOSERVE_HALO_Q4=1, off by default)" OFF)
if(SUMOSERVE_HALO_Q4_BUILD AND NOT SUMOSERVE_GEOMETRY_FILE AND SUMOSERVE_GEOMETRY STREQUAL "q4_lite" AND SUMOSERVE_ENABLE_HIP)
  add_compile_definitions(SUMOSERVE_HALO_Q4_BUILD=1)
  message(STATUS "sumoserve: Strix Halo Qwen4 paths compiled in (SUMOSERVE_HALO_Q4_BUILD; run-time switch SUMOSERVE_HALO_Q4=1)")
elseif(SUMOSERVE_HALO_Q4_BUILD)
  message(STATUS "sumoserve: SUMOSERVE_HALO_Q4_BUILD ignored (it applies to -DSUMOSERVE_ENABLE_HIP=ON -DSUMOSERVE_GEOMETRY=q4_lite only)")
endif()

# Qwen4 .sumoserve experts on the main engine (Q4S: Q4sExpertSource, the q4s_* GPU kernels, the Q4S CPU rows, layout v6, MTP.sumoserve), the q4_lite
# shape of the CUDA and HIP engines only (SUMOSERVE_HAVE_Q4S).  Every other build - Flash-Next and the other shapes, Metal, CPU-only - compiles the
# text it had before: no q4lite sources, no zstd, no .sumoserve reader, no q4s_expert.cu, and the shared files' Q4S code is compiled out.
# engine/sycl sets the same definition from its own SUMOSERVE_SYCL_Q4S (sycl/CMakeLists.txt).  -DSUMOSERVE_Q4S=OFF leaves it out of a q4_lite build.
option(SUMOSERVE_Q4S "CUDA / HIP q4_lite builds: compile the Qwen4 .sumoserve (Q4S) expert route of the main engine" ON)
set(SUMOSERVE_HAVE_Q4S_BUILD OFF)
if(SUMOSERVE_Q4S AND NOT SUMOSERVE_GEOMETRY_FILE AND SUMOSERVE_GEOMETRY STREQUAL "q4_lite" AND
   (SUMOSERVE_ENABLE_CUDA OR SUMOSERVE_ENABLE_HIP OR SUMOSERVE_HIP_GFX906))
  set(SUMOSERVE_HAVE_Q4S_BUILD ON)
  add_compile_definitions(SUMOSERVE_HAVE_Q4S=1)
  message(STATUS "sumoserve: Qwen4 .sumoserve (Q4S) expert route compiled in (SUMOSERVE_HAVE_Q4S)")
endif()

if(_sumoserve_geo_header)
  set(_sumoserve_geo_out "${CMAKE_BINARY_DIR}/sumoserve_geometry")
  file(MAKE_DIRECTORY "${_sumoserve_geo_out}/sumoserve/core")
  file(WRITE "${_sumoserve_geo_out}/sumoserve/core/geometry_selected.hpp.tmp"
       "// written by cmake/sumoserve_geometry.cmake: the shape this build is compiled for\n#pragma once\n#include \"${_sumoserve_geo_header}\"\n")
  configure_file("${_sumoserve_geo_out}/sumoserve/core/geometry_selected.hpp.tmp" "${_sumoserve_geo_out}/sumoserve/core/geometry_selected.hpp" COPYONLY)
  include_directories(BEFORE "${_sumoserve_geo_out}")
  # --kv fp8 (include/sumoserve/kernels/kv_fp8.hpp) is compiled into the non-default geometries only: the Flash-Next kernels stay the text they were
  add_compile_definitions(SUMOSERVE_KV_FP8=1)
  set_property(DIRECTORY APPEND PROPERTY CMAKE_CONFIGURE_DEPENDS "${_sumoserve_geo_header}")
  message(STATUS "sumoserve: compiled geometry ${_sumoserve_geo_label} (${_sumoserve_geo_header})")
else()
  message(STATUS "sumoserve: compiled geometry flash_next (default)")
endif()
