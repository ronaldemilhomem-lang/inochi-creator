// Copyright © 2026, InochiVTuber contributors. SPDX-License-Identifier: BSD-2-Clause
module p08_painel_test;

import bindbc.imgui;
import creator;
import creator.animation.curveedit : curveHandleValue;
import creator.core.actionstack;
import creator.panels.timeline;
import creator.widgets.timeline : MIN_TRACK_HEIGHT;
import fghj : deserializeValue;
import inochi2d;
import std.algorithm : canFind;
import std.exception : enforce;
import std.file : read;
import std.format : format;
import std.stdio : writefln;
import std.string : fromStringz, toStringz;

double clockForTest() { return 0; }

void main(string[] args) {
    auto context = igCreateContext(null);
    scope(exit) igDestroyContext(context);
    auto io = igGetIO();
    io.DisplaySize = ImVec2(1200, 720);
    io.IniFilename = null;
    char* pixels;
    int width, height;
    ImFontAtlas_GetTexDataAsRGBA32(io.Fonts, &pixels, &width, &height);
    inSetTimingFunc(&clockForTest);
    inRegisterNodeType!Node;
    inParameterSetFactory((data) {
        auto parameter = new Parameter();
        data.deserializeValue(parameter);
        return parameter;
    });
    incActionInit();
    auto puppet = inLoadINPPuppet(cast(ubyte[])read(args[1]));
    incActiveProject() = new Project();
    incActivePuppet() = puppet;
    incInitAnimationPlayer(puppet);
    incSetEditMode(EditMode.AnimEdit, false);
    incAnimationChange("Animacao legada");
    auto panel = new TimelinePanel();
    panel.init_();
    panel.visible = true;

    void draw(ImVec2 pointer, bool down = false) {
        io.MousePos = pointer;
        io.MouseDown[0] = down;
        igNewFrame();
        igSetNextWindowPos(ImVec2(10, 10));
        igSetNextWindowSize(ImVec2(950, 465));
        panel.update();
        igRender();
    }
    void click(ImVec2 pointer) {
        draw(pointer);
        draw(pointer, true);
        draw(pointer);
        draw(pointer);
    }
    ImVec2 findControl(ImGuiWindow* window, const(char)* label) {
        enforce(window !is null, "control window was not available");
        auto id = ImGuiWindow_GetID_Str(window, label);
        for (auto y = window.Pos.y + 4; y < window.Pos.y + window.Size.y; y += 6) {
            for (auto x = window.Pos.x + 6; x < window.Pos.x + window.Size.x; x += 8) {
                auto pointer = ImVec2(x, y);
                draw(pointer);
                if (context.HoveredId == id) return pointer;
            }
        }
        throw new Exception("control not reachable: " ~ label.fromStringz.idup);
    }

    draw(ImVec2(0, 0));
    draw(ImVec2(0, 0));
    ImGuiWindow* lanes, toolbar;
    foreach (window; context.Windows.Data[0 .. context.Windows.Size]) {
        const name = window.Name.fromStringz;
        if (name.canFind("LANES_ROOT")) lanes = window;
        if (name.canFind("Toolbar") && (!toolbar || window.Pos.y > toolbar.Pos.y)) toolbar = window;
    }
    enforce(lanes && toolbar, "timeline unavailable");
    click(ImVec2(lanes.Pos.x + 3 * 16, lanes.Pos.y + MIN_TRACK_HEIGHT / 2.0));
    auto animation = incAnimationGet().animation();
    const before = inToJson(*animation);
    click(findControl(toolbar, "Curve"));
    const popupId = ImGuiWindow_GetID_Str(toolbar, "##CurveEditor");
    auto popup = igFindWindowByName("##Popup_%08x".format(popupId).toStringz);
    click(findControl(popup, "Track interpolation"));
    auto combo = igFindWindowByName("##Combo_01");
    click(findControl(combo, "Bézier"));

    auto graph = findControl(popup, "##CurveGraph");
    const graphId = ImGuiWindow_GetID_Str(popup, "##CurveGraph");
    // Find the canvas origin from the same hit area the widget uses.
    do {
        graph.x -= 1;
        draw(graph);
    } while (context.HoveredId == graphId);
    graph.x += 1;
    do {
        graph.y -= 1;
        draw(graph);
    } while (context.HoveredId == graphId);
    graph.y += 1;
    const left = Keyframe(2, .15);
    const right = Keyframe(3, .25, .8);
    const value = curveHandleValue(left.value, right.value, right.tension, false);
    const low = .15 - .012;
    const high = .25 + .012;
    auto handle = ImVec2(graph.x + 12 + 316 / 3.0,
                         cast(float)(graph.y + 8 + (high - value) / (high - low) * 144));
    draw(handle);
    draw(handle, true);
    auto destination = ImVec2(handle.x, handle.y + 32);
    draw(destination, true);
    draw(destination);
    enforce(inToJson(*animation) == before && incActionIndex() == 0, "draft leaked into playback");

    click(findControl(popup, "Apply"));
    const result = animation.lanes[0].frames[1].tension;
    enforce(animation.lanes[0].interpolation == InterpolateMode.Bezier && result < .7f && result >= 0,
            "applying the dragged handle did not change the SDK curve");
    enforce(incActionIndex() == 1, "curve changes did not create one undo action");
    const after = inToJson(*animation);
    incActionUndo();
    enforce(inToJson(*animation) == before, "undo lost the original curve");
    incActionRedo();
    enforce(inToJson(*animation) == after, "redo lost the edited curve");
    writefln(`{"dragged_tension":%.6f,"history_actions":%d,"undo_redo":true,"draft_isolated":true}`, result, incActionIndex());
}
