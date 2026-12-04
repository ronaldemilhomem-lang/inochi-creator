cmake_minimum_required(VERSION 3.20)
project(p08_curvas LANGUAGES CXX)

add_executable(p08_comparacao
    curvas.cpp
    "${IMGUI_SOURCE}/imgui.cpp"
    "${IMGUI_SOURCE}/imgui_draw.cpp"
    "${IMGUI_SOURCE}/imgui_widgets.cpp"
    "${IMGUI_SOURCE}/imgui_tables.cpp"
    "${IMGUIZMO_SOURCE}/ImCurveEdit.cpp"
    "${IMPLOT_SOURCE}/implot.cpp"
    "${IMPLOT_SOURCE}/implot_items.cpp")
target_include_directories(p08_comparacao PRIVATE "${IMGUI_SOURCE}" "${IMGUIZMO_SOURCE}" "${IMPLOT_SOURCE}")
target_compile_features(p08_comparacao PRIVATE cxx_std_17)
set_target_properties(p08_comparacao PROPERTIES RUNTIME_OUTPUT_DIRECTORY_RELEASE "${CMAKE_BINARY_DIR}")
