# Copyright © 2026, InochiVTuber contributors
# Distributed under the 2-Clause BSD License, see LICENSE file.
# SPDX-License-Identifier: BSD-2-Clause
#
# Módulo piloto da P03 em quatro formas, a partir da mesma fonte:
#   ivt_piloto_estatico   biblioteca estática ligada ao executável D (CRT dinâmico /MD,
#                         o mesmo do LDC com -mscrtlib=msvcrt)
#   ivt_piloto            DLL/.so carregada em tempo de execução (CRT estático /MT no
#                         Windows: heap próprio, para provar que a propriedade não depende
#                         de heap compartilhado)
#   ivt_piloto_v2         igual, mas declara ABI maior 2 (o carregador precisa recusar)
#   ivt_piloto_incompleto igual, mas sem ivt_piloto_cancel (símbolo ausente)
cmake_minimum_required(VERSION 3.20)
project(ivt_piloto LANGUAGES C CXX)

option(IVT_SANITIZE "Compilar as bibliotecas compartilhadas com ASan/UBSan (GCC/Clang)" OFF)

set(CMAKE_CXX_STANDARD 17)
set(CMAKE_CXX_STANDARD_REQUIRED ON)
set(CMAKE_CXX_EXTENSIONS OFF)
set(CMAKE_C_STANDARD 11)
set(CMAKE_C_STANDARD_REQUIRED ON)
set(CMAKE_C_EXTENSIONS OFF)

# Saída única, sem subpasta por configuração (Visual Studio usa Release/ por padrão).
set(IVT_OUT "${CMAKE_BINARY_DIR}/saida")
foreach(suffix "" _DEBUG _RELEASE _RELWITHDEBINFO _MINSIZEREL)
  set(CMAKE_RUNTIME_OUTPUT_DIRECTORY${suffix} "${IVT_OUT}")
  set(CMAKE_LIBRARY_OUTPUT_DIRECTORY${suffix} "${IVT_OUT}")
  set(CMAKE_ARCHIVE_OUTPUT_DIRECTORY${suffix} "${IVT_OUT}")
endforeach()

set(IVT_ABI_INCLUDE "${CMAKE_CURRENT_SOURCE_DIR}/../../../native/include")

function(ivt_warnings target)
  if(MSVC)
    target_compile_options(${target} PRIVATE /W4 /WX /permissive- /utf-8 /EHsc)
  else()
    target_compile_options(${target} PRIVATE -Wall -Wextra -Wpedantic -Wshadow -Werror)
  endif()
endfunction()

function(ivt_piloto_library name kind crt)
  add_library(${name} ${kind} src/ivt_piloto.cpp)
  target_include_directories(${name} PRIVATE include "${IVT_ABI_INCLUDE}")
  ivt_warnings(${name})
  set_target_properties(${name} PROPERTIES
    MSVC_RUNTIME_LIBRARY ${crt}
    POSITION_INDEPENDENT_CODE ON)
  if(kind STREQUAL "SHARED")
    target_compile_definitions(${name} PRIVATE IVT_BUILDING_SHARED)
    set_target_properties(${name} PROPERTIES
      C_VISIBILITY_PRESET hidden
      CXX_VISIBILITY_PRESET hidden
      VISIBILITY_INLINES_HIDDEN ON)
    if(NOT MSVC)
      # A visibilidade oculta não cobre instâncias de templates da STL (namespace std
      # tem visibilidade padrão na libstdc++); o version script restringe a tabela.
      set(map "${CMAKE_CURRENT_SOURCE_DIR}/exports.map")
      target_link_options(${name} PRIVATE "-Wl,--no-undefined" "-Wl,--version-script=${map}")
      set_target_properties(${name} PROPERTIES LINK_DEPENDS "${map}")
      if(IVT_SANITIZE)
        target_compile_options(${name} PRIVATE -fsanitize=address,undefined
          -fno-sanitize-recover=undefined -fno-omit-frame-pointer)
        target_link_options(${name} PRIVATE -fsanitize=address,undefined)
      endif()
    endif()
  endif()
endfunction()

ivt_piloto_library(ivt_piloto_estatico STATIC MultiThreadedDLL)
ivt_piloto_library(ivt_piloto SHARED MultiThreaded)
ivt_piloto_library(ivt_piloto_v2 SHARED MultiThreaded)
target_compile_definitions(ivt_piloto_v2 PRIVATE IVT_PILOTO_ABI_MAJOR=2)
ivt_piloto_library(ivt_piloto_incompleto SHARED MultiThreaded)
target_compile_definitions(ivt_piloto_incompleto PRIVATE IVT_PILOTO_OMIT_CANCEL)

# Os cabeçalhos públicos precisam compilar como C11.
add_library(ivt_piloto_cabecalho_c OBJECT src/cabecalho_c.c)
target_include_directories(ivt_piloto_cabecalho_c PRIVATE include "${IVT_ABI_INCLUDE}")
if(MSVC)
  target_compile_options(ivt_piloto_cabecalho_c PRIVATE /W4 /WX /utf-8)
else()
  target_compile_options(ivt_piloto_cabecalho_c PRIVATE -Wall -Wextra -Wpedantic -Werror)
endif()
