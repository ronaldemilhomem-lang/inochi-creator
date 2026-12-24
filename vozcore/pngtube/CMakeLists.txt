# Módulo visual do VozCore. É opcional: o motor de voz não depende dele, e ele não
# se liga ao motor. Só aproveita de lá a fila sem travas, que é um cabeçalho.
cmake_minimum_required(VERSION 3.24)
project(vozcore_pngtube VERSION 0.1.0 LANGUAGES C CXX)

set(CMAKE_CXX_STANDARD 20)
set(CMAKE_CXX_STANDARD_REQUIRED ON)
set(CMAKE_CXX_EXTENSIONS OFF)
set(CMAKE_C_STANDARD 11)
set(CMAKE_C_STANDARD_REQUIRED ON)
set(CMAKE_CXX_VISIBILITY_PRESET hidden)
set(CMAKE_VISIBILITY_INLINES_HIDDEN ON)
set(CMAKE_POSITION_INDEPENDENT_CODE ON)
# Runtime estático: o aplicativo não exige o Visual C++ Redistributable.
set(CMAKE_MSVC_RUNTIME_LIBRARY "MultiThreaded$<$<CONFIG:Debug>:Debug>")

if(MSVC)
  # Desvios só para lugares previstos (CFG) e pilha de retorno protegida pelo processador (CET).
  add_compile_options(/guard:cf)
  add_link_options(/guard:cf /CETCOMPAT)
endif()
if(WIN32)
  add_compile_definitions(NOMINMAX WIN32_LEAN_AND_MEAN UNICODE _UNICODE)
endif()

find_package(Threads REQUIRED)
set(MOTOR "${CMAKE_CURRENT_SOURCE_DIR}/../motor")

# --- Tudo, compartilhado pela DLL e pelos testes ---
add_library(nucleo STATIC src/modulo.cpp src/ritmo.cpp src/voz.cpp)
target_include_directories(nucleo PUBLIC include src "${MOTOR}/src")
target_compile_definitions(nucleo PUBLIC PNGTUBE_EXPORTAR)
target_link_libraries(nucleo PUBLIC Threads::Threads)

add_library(pngtube SHARED src/api.cpp)
set_target_properties(pngtube PROPERTIES OUTPUT_NAME vozcore_pngtube)
target_include_directories(pngtube INTERFACE include)
target_compile_definitions(pngtube PRIVATE PNGTUBE_VERSAO="${PROJECT_VERSION}")
target_link_libraries(pngtube PRIVATE nucleo)

# --- Testes ---
enable_testing()
add_executable(testes_pngtube testes/testes_voz.cpp testes/testes.cpp)
target_include_directories(testes_pngtube PRIVATE "${MOTOR}/testes") # conferir.hpp
target_link_libraries(testes_pngtube PRIVATE nucleo)
add_test(NAME pngtube COMMAND testes_pngtube)

add_executable(abi_c_pngtube testes/abi_c.c)
target_link_libraries(abi_c_pngtube PRIVATE pngtube)
add_test(NAME abi_c_pngtube COMMAND abi_c_pngtube)

foreach(alvo nucleo pngtube testes_pngtube abi_c_pngtube)
  if(MSVC)
    # C4324 só avisa do preenchimento que a fila pede de propósito com alignas.
    target_compile_options(${alvo} PRIVATE /W4 /WX /wd4324 /permissive- /utf-8)
  else()
    target_compile_options(${alvo} PRIVATE -Wall -Wextra -Wpedantic -Werror)
  endif()
endforeach()
