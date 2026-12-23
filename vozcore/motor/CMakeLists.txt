cmake_minimum_required(VERSION 3.24)
project(vozcore VERSION 0.9.0 LANGUAGES C CXX)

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

find_package(Threads REQUIRED)

# --- WebRTC VAD (ver terceiros/webrtc_vad/ORIGEM.md) ---
file(GLOB fontes_vad CONFIGURE_DEPENDS
  terceiros/webrtc_vad/webrtc/common_audio/vad/*.c
  terceiros/webrtc_vad/webrtc/common_audio/signal_processing/*.c)
add_library(webrtc_vad STATIC ${fontes_vad})
target_include_directories(webrtc_vad SYSTEM PUBLIC terceiros/webrtc_vad)
target_compile_options(webrtc_vad PRIVATE $<IF:$<C_COMPILER_ID:MSVC>,/w,-w>)
if(NOT WIN32)
  # O código original desloca números negativos e, com som muito alto, conta com a
  # volta do inteiro de 32 bits, como faz o MSVC. -fwrapv garante isso aqui.
  target_compile_options(webrtc_vad PRIVATE -fno-sanitize=shift -fwrapv)
  target_compile_definitions(webrtc_vad PRIVATE WEBRTC_POSIX)
endif()
target_link_libraries(webrtc_vad PRIVATE Threads::Threads)

# --- Processamento, compartilhado pela DLL e pelos testes ---
add_library(processamento STATIC
  src/analise.cpp src/captura.cpp src/fft.cpp src/fonemas.cpp src/gravacao.cpp src/mfcc.cpp src/motor.cpp src/nivel.cpp src/palavras.cpp src/reamostrador.cpp src/reconhecedor.cpp src/tratamento.cpp
  $<IF:$<BOOL:${WIN32}>,src/captura_wasapi.cpp,src/captura_ausente.cpp>)
target_include_directories(processamento PUBLIC include src)
target_compile_definitions(processamento PUBLIC VOZCORE_EXPORTAR)
target_link_libraries(processamento PUBLIC webrtc_vad Threads::Threads)
if(WIN32)
  target_link_libraries(processamento PUBLIC ole32 avrt propsys ksuser)
endif()

add_library(vozcore SHARED src/api.cpp)
# O aplicativo se chama VozCore.dll, e o Windows não distingue maiúsculas.
set_target_properties(vozcore PROPERTIES OUTPUT_NAME vozcore_motor)
target_include_directories(vozcore INTERFACE include)
target_compile_definitions(vozcore PRIVATE VOZCORE_VERSAO="${PROJECT_VERSION}")
target_link_libraries(vozcore PRIVATE processamento)

# --- Passa um arquivo WAV pelo motor e escreve os quadros em CSV ---
add_executable(quadros_wav ferramentas/quadros_wav.cpp)
target_link_libraries(quadros_wav PRIVATE vozcore)

# --- Mede o tempo de processador com gravações de verdade ---
add_executable(desempenho_wav ferramentas/desempenho_wav.cpp)
target_link_libraries(desempenho_wav PRIVATE vozcore)

# --- Extrai características e fonemas de um corpus, para treinar o modelo ---
add_executable(dados_treino ferramentas/dados_treino.cpp)
target_link_libraries(dados_treino PRIVATE processamento)

# --- Reconhece fonemas em arquivos WAV, para validar o modelo ---
add_executable(fonemas_wav ferramentas/fonemas_wav.cpp)
target_link_libraries(fonemas_wav PRIVATE processamento)

# --- Procura palavras cadastradas em arquivos WAV, para validar ---
add_executable(palavras_wav ferramentas/palavras_wav.cpp)
target_link_libraries(palavras_wav PRIVATE processamento)
add_executable(gravacoes_wav ferramentas/gravacoes_wav.cpp)
target_link_libraries(gravacoes_wav PRIVATE processamento)

# --- Testes ---
enable_testing()
add_executable(testes_motor testes/testes_motor.cpp testes/testes_captura.cpp testes/testes_analise.cpp
  testes/testes_fonemas.cpp testes/testes_palavras.cpp)
target_compile_definitions(testes_motor PRIVATE MODELO="${CMAKE_CURRENT_SOURCE_DIR}/../modelos/pt-br.vzf")
target_link_libraries(testes_motor PRIVATE processamento)
add_test(NAME motor COMMAND testes_motor)

add_executable(testes_api testes/testes_api.cpp)
target_link_libraries(testes_api PRIVATE vozcore Threads::Threads)
add_test(NAME api COMMAND testes_api)

add_executable(abi_c testes/abi_c.c)
target_link_libraries(abi_c PRIVATE vozcore)
add_test(NAME abi_c COMMAND abi_c)

foreach(alvo processamento vozcore quadros_wav desempenho_wav dados_treino fonemas_wav palavras_wav gravacoes_wav testes_motor testes_api abi_c)
  if(MSVC)
    # C4324 só avisa do preenchimento que a fila pede de propósito com alignas.
    target_compile_options(${alvo} PRIVATE /W4 /WX /wd4324 /permissive- /utf-8)
  else()
    target_compile_options(${alvo} PRIVATE -Wall -Wextra -Wpedantic -Werror)
  endif()
endforeach()
