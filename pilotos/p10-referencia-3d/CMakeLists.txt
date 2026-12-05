cmake_minimum_required(VERSION 3.16)
project(p10_candidatos LANGUAGES C CXX)

foreach(dep RAYLIB FASTGLTF SIMDJSON)
    if(NOT IS_DIRECTORY "${${dep}_SOURCE}")
        message(FATAL_ERROR "Provide ${dep}_SOURCE from docs/p10/candidatos.json")
    endif()
endforeach()

set(CMAKE_POSITION_INDEPENDENT_CODE ON)
set(BUILD_SHARED_LIBS OFF)
# An explicit target prevents the fastgltf fallback from downloading sources.
set(SIMDJSON_DEVELOPER_MODE OFF)
add_subdirectory("${SIMDJSON_SOURCE}" simdjson EXCLUDE_FROM_ALL)
add_subdirectory("${FASTGLTF_SOURCE}" fastgltf EXCLUDE_FROM_ALL)

add_library(p10_candidatos SHARED raylib.c gltf.cpp)
target_compile_features(p10_candidatos PRIVATE c_std_99 cxx_std_17)
target_include_directories(p10_candidatos PRIVATE "${RAYLIB_SOURCE}/src")
target_link_libraries(p10_candidatos PRIVATE fastgltf::fastgltf ${CMAKE_DL_LIBS})
if(UNIX)
    target_link_libraries(p10_candidatos PRIVATE m)
endif()
set_target_properties(p10_candidatos PROPERTIES C_VISIBILITY_PRESET hidden CXX_VISIBILITY_PRESET hidden
    RUNTIME_OUTPUT_DIRECTORY "${CMAKE_BINARY_DIR}/$<0:>" LIBRARY_OUTPUT_DIRECTORY "${CMAKE_BINARY_DIR}/$<0:>")
