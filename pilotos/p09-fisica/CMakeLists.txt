cmake_minimum_required(VERSION 3.22)
project(p09_fisica LANGUAGES C CXX)

set(CMAKE_POSITION_INDEPENDENT_CODE ON)
set(CMAKE_CXX_VISIBILITY_PRESET hidden)
set(CMAKE_VISIBILITY_INLINES_HIDDEN ON)
set(BUILD_SHARED_LIBS OFF CACHE BOOL "" FORCE)
set(BOX2D_DISABLE_SIMD ON CACHE BOOL "" FORCE)
add_subdirectory("${BOX2D_SOURCE}" box2d EXCLUDE_FROM_ALL)

set(PBD_FILES "${PBD_SOURCE}/PositionBasedDynamics")
add_library(p09_pbd STATIC
    "${PBD_FILES}/PositionBasedDynamics.cpp"
    "${PBD_FILES}/XPBD.cpp"
    "${PBD_FILES}/MathFunctions.cpp")
target_compile_features(p09_pbd PUBLIC cxx_std_17)
target_include_directories(p09_pbd SYSTEM PUBLIC "${EIGEN_SOURCE}" "${PBD_SOURCE}")
target_compile_definitions(p09_pbd PUBLIC EIGEN_MPL2_ONLY)

add_library(p09_fisica SHARED fisica.cpp)
target_link_libraries(p09_fisica PRIVATE p09_pbd box2d)
set_target_properties(p09_fisica PROPERTIES
    LIBRARY_OUTPUT_DIRECTORY_RELEASE "${CMAKE_BINARY_DIR}"
    RUNTIME_OUTPUT_DIRECTORY_RELEASE "${CMAKE_BINARY_DIR}")
