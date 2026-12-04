cmake_minimum_required(VERSION 3.20)
project(p07_sequenciador LANGUAGES CXX)

add_executable(p07_imguizmo
    imguizmo_probe.cpp
    "${IMGUI_SOURCE}/imgui.cpp"
    "${IMGUI_SOURCE}/imgui_draw.cpp"
    "${IMGUI_SOURCE}/imgui_widgets.cpp"
    "${IMGUI_SOURCE}/imgui_tables.cpp"
    "${IMGUIZMO_SOURCE}/ImSequencer.cpp")
target_include_directories(p07_imguizmo PRIVATE "${IMGUI_SOURCE}" "${IMGUIZMO_SOURCE}")
target_compile_features(p07_imguizmo PRIVATE cxx_std_17)
set_target_properties(p07_imguizmo PROPERTIES RUNTIME_OUTPUT_DIRECTORY_RELEASE "${CMAKE_BINARY_DIR}")
