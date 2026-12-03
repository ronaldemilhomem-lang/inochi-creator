# SPDX-License-Identifier: BSD-2-Clause
cmake_minimum_required(VERSION 3.20)
project(ivt_p05_research LANGUAGES CXX)
add_executable(p05_libigl driver.cpp)
target_compile_features(p05_libigl PRIVATE cxx_std_17)
set_target_properties(p05_libigl PROPERTIES CXX_EXTENSIONS OFF MSVC_RUNTIME_LIBRARY MultiThreaded)
# Headers only: no libigl CMake downloads, viewer, CGAL, BLAS or parallel backend.
target_include_directories(p05_libigl SYSTEM PRIVATE "${P05_LIBIGL_ROOT}/include" "${P05_EIGEN_ROOT}")
target_compile_definitions(p05_libigl PRIVATE EIGEN_MPL2_ONLY EIGEN_DONT_PARALLELIZE)
if(MSVC)
  target_compile_options(p05_libigl PRIVATE /W4 /WX /permissive- /EHsc /utf-8 /fp:precise /sourceDependencies "${CMAKE_CURRENT_BINARY_DIR}/p05-includes.json")
else()
  target_compile_options(p05_libigl PRIVATE -Wall -Wextra -Wpedantic -Werror -ffp-contract=off)
endif()
