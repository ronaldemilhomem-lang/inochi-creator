// Copyright © 2026, InochiVTuber contributors. SPDX-License-Identifier: BSD-2-Clause
#include "imgui.h"
#include "ImCurveEdit.h"
#include "implot.h"

#include <cmath>
#include <iostream>

struct Curve final : ImCurveEdit::Delegate {
    static constexpr ImU32 color = 0xffe53792;
    ImVec2 low{0, 0}, high{1, 1};
    ImVec2 points[2]{{0.15f, 0.20f}, {0.85f, 0.75f}};
    ImCurveEdit::CurveType mode = ImCurveEdit::CurveDiscrete;
    size_t GetCurveCount() override { return 1; }
    ImCurveEdit::CurveType GetCurveType(size_t) const override { return mode; }
    ImVec2& GetMin() override { return low; }
    ImVec2& GetMax() override { return high; }
    size_t GetPointCount(size_t) override { return 2; }
    uint32_t GetCurveColor(size_t) override { return color; }
    ImVec2* GetPoints(size_t) override { return points; }
    int EditPoint(size_t, int index, ImVec2 position) override {
        points[index] = position;
        return index;
    }
    void AddPoint(size_t, ImVec2) override {}
};

int main() {
    ImGui::CreateContext();
    ImPlot::CreateContext();
    auto& io = ImGui::GetIO();
    io.IniFilename = nullptr;
    io.DisplaySize = {850, 700};
    unsigned char* pixels;
    int width, height;
    io.Fonts->GetTexDataAsRGBA32(&pixels, &width, &height);

    Curve curve;
    double x = 0.25, y = 0.30;
    ImVec2 handlePosition, dropPosition;
    auto draw = [&](ImVec2 pointer, bool down = false) {
        io.MousePos = pointer;
        io.MouseDown[0] = down;
        ImGui::NewFrame();
        ImGui::SetNextWindowSize({800, 650});
        ImGui::SetNextWindowPos({10, 10});
        ImGui::Begin("P08 comparisons");
        ImCurveEdit::Edit(curve, {680, 220}, 12);
        if (ImPlot::BeginPlot("P08", {680, 300})) {
            ImPlot::SetupAxesLimits(0, 1, 0, 1, ImGuiCond_Always);
            const double frames[]{0, 0.5, 1}, values[]{0, 0.25, 1};
            ImPlot::PlotLine("Samples", frames, values, 3);
            handlePosition = ImPlot::PlotToPixels(x, y);
            dropPosition = ImPlot::PlotToPixels(0.65, 0.78);
            ImPlot::DragPoint(1, &x, &y, {1, 1, 0, 1}, 8, ImPlotDragToolFlags_NoFit);
            ImPlot::EndPlot();
        }
        ImGui::End();
        ImGui::Render();
        int curveVertices = 0;
        const auto* drawn = ImGui::GetDrawData();
        for (int i = 0; i < drawn->CmdListsCount; ++i)
            for (const auto& v : drawn->CmdLists[i]->VtxBuffer)
                if (v.col == Curve::color) ++curveVertices;
        return curveVertices;
    };
    draw({0, 0});
    const auto stepped = draw({0, 0});
    curve.mode = ImCurveEdit::CurveLinear;
    const auto linear = draw({0, 0});
    curve.mode = ImCurveEdit::CurveBezier;
    const auto bezier = draw({0, 0});
    draw(handlePosition);
    draw(handlePosition, true);
    draw(dropPosition, true);
    draw(dropPosition);
    ImPlot::DestroyContext();
    ImGui::DestroyContext();
    if (stepped <= 0 || linear <= 0 || bezier != 0 || std::abs(x - 0.65) > 0.02 || std::abs(y - 0.78) > 0.02) {
        std::cerr << "Comparison results differ: " << stepped << ", " << linear << ", " << bezier
                  << ", (" << x << ", " << y << ")\n";
        return 1;
    }
    std::cout << "{\"imgui\":\"" << IMGUI_VERSION << "\",\"implot\":\"" << IMPLOT_VERSION
              << "\",\"curveedit_stepped_vertices\":" << stepped << ",\"curveedit_linear_vertices\":" << linear
              << ",\"curveedit_bezier_vertices\":" << bezier << ",\"implot_drag_x\":" << x
              << ",\"implot_drag_y\":" << y << "}\n";
}
