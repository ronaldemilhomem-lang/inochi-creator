// Copyright © 2026, InochiVTuber contributors. SPDX-License-Identifier: BSD-2-Clause
module p07_painel_test;

import bindbc.imgui;
import creator;
import creator.core.actionstack;
import creator.panels.timeline;
import creator.widgets.timeline : MIN_TRACK_HEIGHT;
import fghj : deserializeValue;
import inochi2d;
import std.algorithm : canFind;
import std.exception : enforce;
import std.file : read;
import std.math : abs;
import std.stdio : writefln;
import std.string : fromStringz;

double clockForTest() { return 0; }

void main(string[] args) {
    auto context = igCreateContext(null);
    scope(exit) igDestroyContext(context);
    auto io = igGetIO();
    io.DisplaySize = ImVec2(1000, 520);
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

    void draw(ImVec2 pointer, bool down = false, bool ctrl = false, float wheel = 0) {
        io.MousePos = pointer;
        io.MouseDown[0] = down;
        io.KeyCtrl = ctrl;
        io.MouseWheel = wheel;
        igNewFrame();
        igSetNextWindowPos(ImVec2(10, 10));
        igSetNextWindowSize(ImVec2(950, 465));
        panel.update();
        igRender();
    }

    void click(ImVec2 pointer, bool ctrl = false) {
        draw(pointer, false, ctrl);
        draw(pointer, true, ctrl);
        draw(pointer, false, ctrl);
    }

    draw(ImVec2(0, 0));
    draw(ImVec2(0, 0));
    ImGuiWindow* lanes, toolbar;
    foreach (window; context.Windows.Data[0 .. context.Windows.Size]) {
        auto name = window.Name.fromStringz;
        if (name.canFind("LANES_ROOT")) lanes = window;
        if (name.canFind("Toolbar") && (!toolbar || window.Pos.y > toolbar.Pos.y)) toolbar = window;
    }
    enforce(lanes && toolbar, "timeline's tracks and toolbar did not draw");
    auto origin = lanes.Pos;
    click(ImVec2(origin.x + 2 * 16, origin.y + MIN_TRACK_HEIGHT / 2.0));
    click(ImVec2(origin.x + 4 * 16, origin.y + MIN_TRACK_HEIGHT * 1.5), true);
    enforce(incAnimationGet().frame == 2, "click did not seek, or Ctrl+click changed the playhead");

    auto animation = incAnimationGet().animation();
    auto before = inToJson(*animation);
    const button = ImGuiWindow_GetID_Str(toolbar, "-1", null);
    ImVec2 target;
    // Find the rendered control by its ImGui ID independently of text widths.
    for (float x = toolbar.Pos.x + 1; x < toolbar.Pos.x + toolbar.Size.x; x += 5) {
        auto point = ImVec2(x, toolbar.Pos.y + 10);
        draw(point);
        if (context.HoveredId == button) {
            target = point;
            break;
        }
    }
    enforce(target.x > 0, "move button is unreachable after selecting the keys");
    click(target);
    enforce(animation.lanes[0].frames[0].frame == 1 && animation.lanes[1].frames[0].frame == 3,
            "toolbar did not move both selected keys by one frame");
    enforce(incActionIndex() == 1, "group edit did not create exactly one history action");
    auto after = inToJson(*animation);
    incActionUndo();
    enforce(inToJson(*animation) == before, "history Undo did not restore the original animation");
    incActionRedo();
    enforce(inToJson(*animation) == after, "history Redo did not restore the edited animation");

    const cursorX = 232;
    auto zoomPosition = ImVec2(origin.x + cursorX, origin.y + 10);
    draw(zoomPosition, false, true, 2);
    draw(zoomPosition);
    draw(zoomPosition);
    auto scale = lanes.ContentSize.x / (animation.length - 1);
    auto anchoredFrame = (cursorX + lanes.Scroll.x) / scale;
    enforce(scale > 16 && abs(anchoredFrame - 14.5) < 0.1, "zoom moved the frame below the cursor");
    writefln(`{"moved_frames":[%s,%s],"undo_history_actions":%s,"zoom_px_per_frame":%.4f,"anchored_frame":%.4f}`,
             animation.lanes[0].frames[0].frame, animation.lanes[1].frames[0].frame, incActionIndex(),
             scale, anchoredFrame);
}
