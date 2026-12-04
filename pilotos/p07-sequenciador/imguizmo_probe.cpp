// Copyright © 2026, InochiVTuber contributors. SPDX-License-Identifier: BSD-2-Clause
#include "imgui.h"
#include "imgui_internal.h"
#include "ImSequencer.h"

#include <cmath>
#include <iostream>
#include <stdexcept>

struct Sequence final : ImSequencer::SequenceInterface {
    int starts[2]{10, 24};
    int ends[2]{14, 28};
    int editsStarted = 0;
    int editsEnded = 0;
    ImRect rows[2];
    float scale = 0;

    int GetFrameMin() const override { return 0; }
    int GetFrameMax() const override { return 200; }
    int GetItemCount() const override { return 2; }
    const char* GetItemLabel(int index) const override { return index == 0 ? "X" : "Y"; }
    void BeginEdit(int) override { ++editsStarted; }
    void EndEdit() override { ++editsEnded; }

    void Get(int index, int** start, int** end, int* type, unsigned int* color) override {
        if (start) *start = &starts[index];
        if (end) *end = &ends[index];
        if (type) *type = 0;
        if (color) *color = 0xff647889;
    }

    void CustomDrawCompact(int index, ImDrawList*, const ImRect& rect, const ImRect& clip) override {
        rows[index] = clip;
        scale = rect.GetWidth() / (GetFrameMax() - GetFrameMin() + 1);
    }

    ImVec2 itemCenter(int index) const {
        float frame = (starts[index] + ends[index] + 1) * 0.5f;
        return {rows[index].Min.x + frame * scale, rows[index].GetCenter().y};
    }
};

void require(bool condition, const char* error) {
    if (!condition) throw std::runtime_error(error);
}

int main() {
    ImGui::CreateContext();
    auto& io = ImGui::GetIO();
    io.IniFilename = nullptr;
    io.DisplaySize = ImVec2(900, 450);
    unsigned char* pixels;
    int fontWidth, fontHeight;
    io.Fonts->GetTexDataAsRGBA32(&pixels, &fontWidth, &fontHeight);
    ImGui::GetStyle().ItemSpacing = ImVec2(0, 0);

    Sequence sequence;
    int current = 0;
    int first = 0;
    int selected = -1;
    bool expanded = true;
    ImVec2 canvasPosition, canvasSize;

    auto frame = [&](ImVec2 pointer, bool down = false, bool ctrl = false, float wheel = 0) {
        io.MousePos = pointer;
        io.MouseDown[0] = down;
        io.KeyCtrl = ctrl;
        io.MouseWheel = wheel;
        ImGui::NewFrame();
        ImGui::SetNextWindowPos(ImVec2(10, 10));
        ImGui::SetNextWindowSize(ImVec2(860, 420));
        ImGui::Begin("Comparação P07", nullptr,
                     ImGuiWindowFlags_NoTitleBar | ImGuiWindowFlags_NoMove | ImGuiWindowFlags_NoResize);
        canvasPosition = ImGui::GetCursorScreenPos();
        canvasSize = ImGui::GetContentRegionAvail();
        ImSequencer::Sequencer(&sequence, &current, &expanded, &selected, &first, ImSequencer::SEQUENCER_EDIT_ALL);
        ImGui::End();
        ImGui::Render();
    };
    auto click = [&](ImVec2 pointer, bool ctrl = false) {
        frame(pointer, false, ctrl);
        frame(pointer, true, ctrl);
        frame(pointer, false, ctrl);
    };

    try {
        frame(ImVec2(0, 0));
        frame(ImVec2(0, 0));
        const float scaleBefore = sequence.scale;
        require(scaleBefore > 0, "ImSequencer did not draw the tracks");
        click(sequence.itemCenter(0));
        require(selected == 0, "first range was not selected");
        click(sequence.itemCenter(1), true);
        require(selected == 1, "Ctrl+click did not replace the selected range");

        const auto center = sequence.itemCenter(1);
        const ImVec2 target(center.x + 3 * scaleBefore + 1, center.y);
        frame(center);
        frame(center, true);
        frame(target, true);
        frame(target);
        require(sequence.starts[0] == 10 && sequence.ends[0] == 14, "unselected range changed");
        require(sequence.starts[1] == 27 && sequence.ends[1] == 31, "range was not moved by three frames");
        require(sequence.editsStarted == 3 && sequence.editsEnded == 3, "incomplete edit callbacks");

        click(ImVec2(sequence.rows[0].Min.x + 36.25f * scaleBefore, canvasPosition.y + 10));
        require(current == 36, "header seek did not reach frame 36");
        frame(sequence.itemCenter(1), false, true, 2);
        frame(sequence.itemCenter(1));
        require(sequence.scale == scaleBefore, "unexpected Ctrl+wheel scale change");

        // Measure the scrollbar handle using the drawn viewport's geometry.
        const float trackWidth = canvasSize.x - 200;
        const float thumbWidth = std::floor(trackWidth / scaleBefore) / sequence.GetFrameMax() * trackWidth;
        ImVec2 handle(canvasPosition.x + 200 + thumbWidth - 5, canvasPosition.y + canvasSize.y - 17);
        const ImVec2 resize(handle.x - 30, handle.y);
        frame(handle);
        frame(handle, true);
        frame(resize, true);
        frame(resize);
        require(sequence.scale > scaleBefore, "scrollbar handle did not zoom");

        std::cout << "{\"imgui\":\"" << IMGUI_VERSION << "\",\"last_selected\":" << selected
                  << ",\"other_range\":[" << sequence.starts[0] << "," << sequence.ends[0]
                  << "],\"dragged_range\":[" << sequence.starts[1] << "," << sequence.ends[1]
                  << "],\"seek_frame\":" << current << ",\"ctrl_wheel_zoom\":false,\"scale_before\":"
                  << scaleBefore << ",\"scale_after_scrollbar_resize\":" << sequence.scale << "}\n";
    } catch (const std::exception& error) {
        std::cerr << error.what() << '\n';
        ImGui::DestroyContext();
        return 1;
    }
    ImGui::DestroyContext();
    return 0;
}
