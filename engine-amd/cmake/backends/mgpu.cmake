# cmake/backends/mgpu.cmake - sumoserve_mgpu, the shared multi-GPU layer (PLAN-MULTIGPU.md section 3), phase P0: nothing in the engine calls it yet.
#
#   sumoserve_mgpu_core   CPU only, no GPU header: the topology data model (DeviceSet, JSON), the placement planner, the transport choice, PCIe/sysfs reading.
#                      Built wherever tests are built or a GPU backend is on; its unit tests need no GPU and run on any CPU runner.
#   sumoserve_mgpu        GPU builds (CUDA, and HIP through the hip_compat shim): DeviceGuard, the topology probe, the peer-copy and host-staged transports.
#   sumoserve-topo        the probe as a program (`sumoserve topo --json` in the Terminal runs it).
#
# Called from CMakeLists.txt after sumoserve_cpu_tests(); `_sumoserve_gpu_runtime_target` / `_sumoserve_gpu_include_directories` are set by then.
macro(sumoserve_mgpu)
  if(SUMOSERVE_BUILD_TESTS OR SUMOSERVE_ENABLE_CUDA OR SUMOSERVE_ENABLE_HIP)
    add_library(sumoserve_mgpu_core STATIC
      src/mgpu/device_set.cpp src/mgpu/placement.cpp src/mgpu/transport_choice.cpp src/mgpu/pcie_link.cpp)
    target_include_directories(sumoserve_mgpu_core PUBLIC ${CMAKE_CURRENT_SOURCE_DIR}/include)
    target_compile_features(sumoserve_mgpu_core PUBLIC cxx_std_20)
    target_link_libraries(sumoserve_mgpu_core PUBLIC sumoserve_warnings ${CMAKE_DL_LIBS})
  endif()

  if(SUMOSERVE_BUILD_TESTS)
    foreach(_t device_set_test placement_test transport_choice_test pcie_link_test)
      add_executable(mgpu_${_t} tests/mgpu/${_t}.cpp)
      target_link_libraries(mgpu_${_t} PRIVATE sumoserve_mgpu_core)
      add_test(NAME mgpu_${_t} COMMAND mgpu_${_t})
      set_tests_properties(mgpu_${_t} PROPERTIES TIMEOUT 120)
    endforeach()
  endif()

  if(SUMOSERVE_ENABLE_CUDA OR SUMOSERVE_ENABLE_HIP)
    add_library(sumoserve_mgpu STATIC
      src/mgpu/device_guard.cpp src/mgpu/probe.cpp src/mgpu/probe_kernels.cu src/mgpu/transport_rt.cpp)
    target_include_directories(sumoserve_mgpu PUBLIC ${CMAKE_CURRENT_SOURCE_DIR}/include PRIVATE ${_sumoserve_gpu_include_directories})
    target_link_libraries(sumoserve_mgpu PUBLIC sumoserve_mgpu_core ${_sumoserve_gpu_runtime_target})

    add_executable(sumoserve-topo src/mgpu/topo_main.cpp)
    sumoserve_utf8_manifest(sumoserve-topo)
    target_link_libraries(sumoserve-topo PRIVATE sumoserve_mgpu)

    # GPU tests: a stated skip (exit 77) on a machine with too few devices, never a silent pass
    if(SUMOSERVE_BUILD_TESTS)
      foreach(_t device_guard_test probe_test transport_test)
        add_executable(mgpu_${_t} tests/mgpu/${_t}.cpp)
        target_include_directories(mgpu_${_t} PRIVATE ${_sumoserve_gpu_include_directories})
        target_link_libraries(mgpu_${_t} PRIVATE sumoserve_mgpu)
        add_test(NAME mgpu_${_t} COMMAND mgpu_${_t})
        set_tests_properties(mgpu_${_t} PROPERTIES TIMEOUT 300 SKIP_RETURN_CODE 77)
      endforeach()
    endif()
  endif()
endmacro()
