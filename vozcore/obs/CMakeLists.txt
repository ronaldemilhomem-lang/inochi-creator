# Plugin do OBS Studio. É opcional e não depende do motor: só lê a conexão local e a imagem do personagem.
cmake_minimum_required(VERSION 3.25)
project(vozcore_obs LANGUAGES CXX)
set(CMAKE_CXX_STANDARD 20)
set(CMAKE_CXX_STANDARD_REQUIRED ON)
set(CMAKE_CXX_EXTENSIONS OFF)
if(MSVC)
  # Desvios só para lugares previstos (CFG) e pilha de retorno protegida pelo processador (CET).
  add_compile_options(/guard:cf)
  add_link_options(/guard:cf /CETCOMPAT)
endif()
find_package(Threads REQUIRED)

add_library(vozcore-obs MODULE src/plugin.cpp src/leitor.cpp src/desenho.cpp src/personagem.cpp)
# Só um cabeçalho: como o personagem do PNGTube chega aqui.
target_include_directories(vozcore-obs PRIVATE "${CMAKE_CURRENT_SOURCE_DIR}/../pngtube/include")
set_target_properties(vozcore-obs PROPERTIES PREFIX "" CXX_VISIBILITY_PRESET hidden)

if(WIN32)
  # No Windows, preparar.ps1 baixa os cabeçalhos e cria a biblioteca de importação.
  set(OBS_CABECALHOS "" CACHE PATH "Pasta libobs do código do OBS")
  set(OBS_BIBLIOTECA "" CACHE FILEPATH "obs.lib")
  target_include_directories(vozcore-obs SYSTEM PRIVATE "${OBS_CABECALHOS}" "${CMAKE_CURRENT_SOURCE_DIR}/windows")
  target_link_libraries(vozcore-obs PRIVATE "${OBS_BIBLIOTECA}" advapi32)
else()
  find_package(libobs REQUIRED)
  target_link_libraries(vozcore-obs PRIVATE OBS::libobs)
endif()
target_link_libraries(vozcore-obs PRIVATE Threads::Threads)

if(MSVC)
  target_compile_definitions(vozcore-obs PRIVATE UNICODE _UNICODE NOMINMAX WIN32_LEAN_AND_MEAN)
  target_compile_options(vozcore-obs PRIVATE /W4 /WX /permissive- /utf-8 /external:W0)
  set_property(TARGET vozcore-obs PROPERTY MSVC_RUNTIME_LIBRARY "MultiThreaded$<$<CONFIG:Debug>:Debug>")
else()
  target_compile_options(vozcore-obs PRIVATE -Wall -Wextra -Werror)
endif()
