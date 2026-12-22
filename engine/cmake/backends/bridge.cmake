# cmake/backends/bridge.cmake - sumoserve_bridge: SumoServe Cache Bridge (include/sumoserve/bridge/q4_cache_bridge.hpp), the hybrid
# KV / GDN / QSA-indexer cache translator between two model geometries, and its `.sumoserve-bridge` weight container.
#
#   sumoserve_bridge           portable C++20 library, no GPU dependency; with CUDA on (and not HIP) it also compiles
#                           src/bridge/q4_cache_bridge_cuda.cu (the batched GDN-state GEMMs) and defines
#                           SUMOSERVE_BRIDGE_HAVE_CUDA for its users.  Opt-in: no engine binary links it.
#   test_q4_cache_bridge    unit tests (container, head pairing, RoPE, identity, GDN timing, needle retention,
#                           multi-turn segments); registered with ctest when SUMOSERVE_BUILD_TESTS is on.
#
# Built when SUMOSERVE_BUILD_TESTS or SUMOSERVE_BUILD_BRIDGE is on.  Call sumoserve_bridge() after the CUDA toolchain is set up
# (next to sumoserve_mgpu()).  The paths are taken from this file's location, so the macro also works from a harness
# project that includes this file directly.
set(_sumoserve_bridge_root "${CMAKE_CURRENT_LIST_DIR}/../..")
option(SUMOSERVE_BUILD_BRIDGE "Build sumoserve_bridge (hybrid cache translator) without the tests" OFF)

macro(sumoserve_bridge)
  if(SUMOSERVE_BUILD_TESTS OR SUMOSERVE_BUILD_BRIDGE)
    add_library(sumoserve_bridge STATIC ${_sumoserve_bridge_root}/src/bridge/q4_cache_bridge.cpp)
    target_include_directories(sumoserve_bridge PUBLIC ${_sumoserve_bridge_root}/include)
    target_compile_features(sumoserve_bridge PUBLIC cxx_std_20)
    if(TARGET sumoserve_warnings)
      target_link_libraries(sumoserve_bridge PRIVATE sumoserve_warnings)
    endif()
    find_package(Threads)
    if(Threads_FOUND)
      target_link_libraries(sumoserve_bridge PUBLIC Threads::Threads)
    endif()
    set(_sumoserve_bridge_cuda OFF)
    if(SUMOSERVE_ENABLE_CUDA AND NOT SUMOSERVE_ENABLE_HIP AND NOT SUMOSERVE_HIP_GFX906 AND CMAKE_CUDA_COMPILER)
      if(NOT TARGET CUDA::cudart)
        find_package(CUDAToolkit QUIET)
      endif()
      if(TARGET CUDA::cudart)
        set(_sumoserve_bridge_cuda ON)
      endif()
    endif()
    if(_sumoserve_bridge_cuda)
      target_sources(sumoserve_bridge PRIVATE ${_sumoserve_bridge_root}/src/bridge/q4_cache_bridge_cuda.cu)
      set_source_files_properties(${_sumoserve_bridge_root}/src/bridge/q4_cache_bridge_cuda.cu PROPERTIES LANGUAGE CUDA)
      set_target_properties(sumoserve_bridge PROPERTIES CUDA_STANDARD 20 CUDA_STANDARD_REQUIRED ON)
      target_compile_definitions(sumoserve_bridge PUBLIC SUMOSERVE_BRIDGE_HAVE_CUDA=1)
      target_link_libraries(sumoserve_bridge PUBLIC CUDA::cudart)
    endif()
  endif()

  if(SUMOSERVE_BUILD_TESTS)
    add_executable(test_q4_cache_bridge ${_sumoserve_bridge_root}/tests/bridge/test_q4_cache_bridge.cpp)
    target_link_libraries(test_q4_cache_bridge PRIVATE sumoserve_bridge)
    if(TARGET sumoserve_warnings)
      target_link_libraries(test_q4_cache_bridge PRIVATE sumoserve_warnings)
    endif()
    add_test(NAME test_q4_cache_bridge COMMAND test_q4_cache_bridge)
    set_tests_properties(test_q4_cache_bridge PROPERTIES TIMEOUT 600)
  endif()
endmacro()
