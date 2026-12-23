cmake_minimum_required(VERSION 3.24)
project(vozcore VERSION 0.1.0 LANGUAGES C CXX)

set(CMAKE_CXX_STANDARD 20)
set(CMAKE_CXX_STANDARD_REQUIRED ON)
set(CMAKE_CXX_EXTENSIONS OFF)
set(CMAKE_C_STANDARD 11)
set(CMAKE_C_STANDARD_REQUIRED ON)
set(CMAKE_CXX_VISIBILITY_PRESET hidden)
set(CMAKE_VISIBILITY_INLINES_HIDDEN ON)
# Runtime estático: o aplicativo não exige o Visual C++ Redistributable.
set(CMAKE_MSVC_RUNTIME_LIBRARY "MultiThreaded$<$<CONFIG:Debug>:Debug>")

find_package(Threads REQUIRED)

add_library(vozcore SHARED src/api.cpp src/nivel.cpp)
target_include_directories(vozcore PUBLIC include PRIVATE src)
target_compile_definitions(vozcore PRIVATE
  VOZCORE_EXPORTAR VOZCORE_VERSAO="${PROJECT_VERSION}")

enable_testing()
add_executable(testes_motor testes/testes_motor.cpp src/nivel.cpp)
target_include_directories(testes_motor PRIVATE src)
target_link_libraries(testes_motor PRIVATE vozcore Threads::Threads)
add_test(NAME motor COMMAND testes_motor)

add_executable(abi_c testes/abi_c.c)
target_link_libraries(abi_c PRIVATE vozcore)
add_test(NAME abi_c COMMAND abi_c)

foreach(alvo vozcore testes_motor abi_c)
  if(MSVC)
    # C4324 só avisa do preenchimento que a fila pede de propósito com alignas.
    target_compile_options(${alvo} PRIVATE /W4 /WX /wd4324 /permissive- /utf-8)
  else()
    target_compile_options(${alvo} PRIVATE -Wall -Wextra -Wpedantic -Werror)
  endif()
endforeach()
