/*
    Copyright © 2026, InochiVTuber contributors
    SPDX-License-Identifier: BSD-2-Clause
*/
module creator.widgets.curvegraph;

import bindbc.imgui;
import creator.animation.curveedit;
import creator.widgets : incText, incTooltip;
import i18n;
import inochi2d.core : InterpolateMode;
import std.algorithm : clamp, min, max;
import std.format : format;
import std.math : isFinite;

private const(char)* curveModeLabel(InterpolateMode mode) {
    switch (mode) {
        case InterpolateMode.Nearest: return __("Nearest");
        case InterpolateMode.Stepped: return __("Constant");
        case InterpolateMode.Linear: return __("Linear");
        case InterpolateMode.Cubic: return __("Cubic");
        case InterpolateMode.Bezier: return __("Bézier");
        default: return "";
    }
}

private void drawCurveGraph(ref CurveEdit edit, ref int draggedHandle) {
    const start = edit.start;
    const end = edit.end;
    auto preview = edit.preview();
    float[65] samples;
    double low = min(start.value, end.value);
    double high = max(start.value, end.value);
    foreach (i, ref value; samples) {
        auto frame = start.frame + (cast(double)end.frame - start.frame) * i / (samples.length - 1);
        value = preview.get(cast(float)frame);
        if (isFinite(value)) {
            low = min(low, value);
            high = max(high, value);
        }
    }
    const padding = max((high - low) * 0.12, 0.01);
    low -= padding;
    high += padding;

    igInvisibleButton("##CurveGraph", ImVec2(340, 160));
    ImVec2 upper, lower;
    igGetItemRectMin(&upper);
    igGetItemRectMax(&lower);
    const origin = ImVec2(upper.x + 12, upper.y + 8);
    const width = lower.x - origin.x - 12;
    const height = lower.y - origin.y - 8;
    ImVec2 point(double x, double y) {
        return ImVec2(cast(float)(origin.x + x * width), cast(float)(origin.y + (high - y) / (high - low) * height));
    }
    auto list = igGetWindowDrawList();
    const grid = igGetColorU32(ImGuiCol.Separator);
    const line = igGetColorU32(ImGuiCol.PlotLinesHovered);
    const handleColor = igGetColorU32(ImGuiCol.SliderGrabActive);
    ImDrawList_AddRectFilled(list, upper, lower, igGetColorU32(ImGuiCol.FrameBg));
    foreach (i; 1 .. 4) {
        const fraction = i / 4.0;
        ImDrawList_AddLine(list, point(fraction, high), point(fraction, low), grid);
        const value = low + (high - low) * fraction;
        ImDrawList_AddLine(list, point(0, value), point(1, value), grid);
    }
    if (edit.mode == InterpolateMode.Nearest) {
        auto before = point(0.5, samples[0]);
        auto after = point(0.5, samples[$-1]);
        ImDrawList_AddLine(list, point(0, samples[0]), before, line, 2);
        ImDrawList_AddLine(list, before, after, line, 2);
        ImDrawList_AddLine(list, after, point(1, samples[$-1]), line, 2);
    } else if (edit.mode == InterpolateMode.Stepped) {
        ImDrawList_AddLine(list, point(0, samples[0]), point(0, start.value), line, 2);
        ImDrawList_AddLine(list, point(0, start.value), point(1, start.value), line, 2);
    } else {
        foreach (i; 1 .. samples.length) {
            if (!isFinite(samples[i - 1]) || !isFinite(samples[i])) continue;
            ImDrawList_AddLine(list, point((i - 1.0) / (samples.length - 1), samples[i-1]),
                               point(cast(double)i / (samples.length - 1), samples[i]), line, 2);
        }
    }
    auto from = point(0, start.value);
    auto to = point(1, end.value);
    ImDrawList_AddCircleFilled(list, from, 4, line);
    ImDrawList_AddCircleFilled(list, to, 4, line);

    bool handles = edit.mode == InterpolateMode.Bezier && start.value != end.value &&
                   edit.tension >= 0 && edit.tension <= 1;
    auto left = point(1.0 / 3, curveHandleValue(start.value, end.value, edit.tension, false));
    auto right = point(2.0 / 3, curveHandleValue(start.value, end.value, edit.tension, true));
    if (igIsItemActivated() && handles) {
        auto mouse = igGetIO().MousePos;
        bool hit(ImVec2 handle) {
            auto dx = handle.x - mouse.x;
            auto dy = handle.y - mouse.y;
            return dx * dx + dy * dy <= 100;
        }
        if (hit(left)) draggedHandle = 1;
        else if (hit(right)) draggedHandle = 2;
    }
    if (!igIsItemActive()) draggedHandle = 0;
    if (handles && draggedHandle) {
        auto value = high - (igGetIO().MousePos.y - origin.y) / height * (high - low);
        edit.tension = curveTensionAt(start.value, end.value, value, draggedHandle == 2, edit.tension);
        left = point(1.0 / 3, curveHandleValue(start.value, end.value, edit.tension, false));
        right = point(2.0 / 3, curveHandleValue(start.value, end.value, edit.tension, true));
    }
    if (handles) {
        ImDrawList_AddLine(list, from, left, handleColor, 1);
        ImDrawList_AddLine(list, to, right, handleColor, 1);
        ImDrawList_AddCircleFilled(list, left, 5, handleColor);
        ImDrawList_AddCircleFilled(list, right, 5, handleColor);
    }
    if (igIsItemHovered()) {
        auto fraction = clamp((igGetIO().MousePos.x - origin.x) / width, 0, 1);
        auto frame = cast(float)(start.frame + (cast(double)end.frame - start.frame) * fraction);
        incTooltip(_("Frame %.2f  Value %.3f").format(frame, preview.get(frame)));
    }
}

enum CurvePopupResult { pending, apply, cancel }

CurvePopupResult incCurveControls(ref CurveEdit edit, ref int draggedHandle) {
    incText(_("Frames %d to %d").format(edit.start.frame, edit.end.frame));
    if (igBeginCombo(__("Track interpolation"), curveModeLabel(edit.mode))) {
        foreach (mode; [InterpolateMode.Stepped, InterpolateMode.Linear, InterpolateMode.Bezier,
                        InterpolateMode.Nearest, InterpolateMode.Cubic]) {
            if (igSelectable(curveModeLabel(mode), edit.mode == mode) && mode != edit.mode) {
                edit.mode = mode;
                edit.tension = mode == InterpolateMode.Bezier ? clamp(edit.end.tension, 0, 1) : edit.end.tension;
            }
        }
        igEndCombo();
    }
    if (edit.mode == InterpolateMode.Bezier) {
        igSliderFloat(__("Segment tension"), &edit.tension, 0, 1, "%.2f", ImGuiSliderFlags.AlwaysClamp);
        incTooltip(_("Drag either handle to adjust both linked tangents."));
    }
    drawCurveGraph(edit, draggedHandle);
    igBeginDisabled(!edit.changed);
    const apply = igButton(__("Apply"));
    igEndDisabled();
    igSameLine();
    if (igButton(__("Cancel"))) return CurvePopupResult.cancel;
    return apply ? CurvePopupResult.apply : CurvePopupResult.pending;
}
