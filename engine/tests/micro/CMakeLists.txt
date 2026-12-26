# The micro engine: a small model on the processor, for testing the app where no GPU engine runs (see micro_engine.cpp).
cmake_minimum_required(VERSION 3.24)
project(sumoserve_micro LANGUAGES C CXX)

set(CMAKE_CXX_STANDARD 17)
set(CMAKE_CXX_STANDARD_REQUIRED ON)
if(NOT CMAKE_BUILD_TYPE)
  set(CMAKE_BUILD_TYPE Release)
endif()

include(${CMAKE_CURRENT_SOURCE_DIR}/../../cmake/sumoserve_ggml.cmake)
sumoserve_ggml_resolve("${CMAKE_CURRENT_SOURCE_DIR}/../..")
sumoserve_ggml_configure_root()

find_package(Threads REQUIRED)
add_executable(sumoserve-micro micro_engine.cpp)
target_compile_options(sumoserve-micro PRIVATE -Wall -Wextra)
target_link_libraries(sumoserve-micro PRIVATE ggml-base ggml-cpu Threads::Threads)
