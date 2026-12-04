/*
    Copyright © 2026, InochiVTuber contributors
    SPDX-License-Identifier: BSD-2-Clause
*/
module creator.animation.curveedit;

import creator.animation.timelineedit : TimelineKey;
import inochi2d.core : InterpolateMode;
import inochi2d.core.animation.animation : Animation, AnimationLane, AnimationParameterRef, Keyframe;
import std.algorithm : clamp, countUntil, min;
import std.math : isFinite;

bool curveModeSupported(InterpolateMode mode) {
    return mode == InterpolateMode.Nearest || mode == InterpolateMode.Stepped ||
           mode == InterpolateMode.Linear || mode == InterpolateMode.Cubic || mode == InterpolateMode.Bezier;
}

/// Equivalent Bézier handles for the SDK's Hermite segment. X stays at 1/3 or 2/3.
double curveHandleValue(float from, float to, float tension, bool right) {
    auto offset = (cast(double)to - from) * (2.0 * tension / 3);
    return right ? to - offset : from + offset;
}

float curveTensionAt(float from, float to, double value, bool right, float fallback) {
    if (from == to || !isFinite(value)) return fallback;
    auto offset = right ? to - value : value - from;
    return cast(float)clamp(1.5 * offset / (cast(double)to - from), 0, 1);
}

private AnimationLane* findCurveLane(ref Animation animation, const(AnimationParameterRef)* laneRef) {
    if (laneRef is null) return null;
    AnimationLane* lane;
    foreach (ref candidate; animation.lanes) {
        if (candidate.paramRef !is laneRef) continue;
        if (lane) return null;
        lane = &candidate;
    }
    return lane;
}

/// Keep both neighbors that the SDK's legacy cubic mode needs.
private auto curveWindow(T)(T[] frames, size_t incoming) {
    auto first = incoming > 1 ? incoming - 2 : 0;
    return frames[first .. min(incoming + 2, frames.length)];
}

/// A draft for the segment ending at the selected key. Mode belongs to the whole track.
struct CurveEdit {
    private TimelineKey key;
    private AnimationLane original;
    private size_t incoming;
    InterpolateMode mode;
    float tension;

    @property Keyframe start() const { return original.frames[incoming - 1]; }
    @property Keyframe end() const { return original.frames[incoming]; }

    @property bool changed() const {
        return original.frames.length && (mode != original.interpolation || tension != end.tension);
    }

    AnimationLane preview() const {
        AnimationLane lane;
        lane.interpolation = mode;
        lane.frames = original.frames.dup;
        lane.frames[incoming].tension = tension;
        return lane;
    }

    bool apply(ref Animation animation, bool forward) const {
        if (!changed || !curveModeSupported(mode)) return false;
        if (mode == InterpolateMode.Bezier) {
            if (!isFinite(tension) || tension < 0 || tension > 1) return false;
        } else if (tension != end.tension) {
            return false;
        }
        auto lane = findCurveLane(animation, key.lane);
        auto expectedMode = forward ? original.interpolation : mode;
        if (!lane || lane.interpolation != expectedMode || end.frame >= animation.length) return false;

        auto index = lane.frames.countUntil!(frame => frame.frame == key.frame);
        if (index <= 0) return false;
        auto frames = curveWindow(lane.frames, cast(size_t)index);
        if (frames.length != original.frames.length) return false;
        foreach (i, frame; frames) {
            Keyframe expected = original.frames[i];
            if (!forward && i == incoming) expected.tension = tension;
            if (frame != expected) return false;
        }
        lane.interpolation = forward ? mode : original.interpolation;
        lane.frames[index].tension = forward ? tension : end.tension;
        return true;
    }
}

bool prepareCurveEdit(ref Animation animation, TimelineKey key, out CurveEdit edit) {
    auto lane = findCurveLane(animation, key.lane);
    if (!lane || !curveModeSupported(lane.interpolation)) return false;
    auto index = lane.frames.countUntil!(frame => frame.frame == key.frame);
    if (index <= 0 || key.frame >= animation.length) return false;
    auto frames = curveWindow(lane.frames, cast(size_t)index);
    foreach (i, frame; frames) {
        if (frame.frame < 0 || frame.frame >= animation.length || !isFinite(frame.value) || !isFinite(frame.tension) ||
            (i && frames[i-1].frame >= frame.frame)) return false;
    }
    if (cast(float)lane.frames[index - 1].frame >= cast(float)key.frame) return false;
    edit.key = key;
    edit.original.frames = frames.dup;
    edit.original.interpolation = lane.interpolation;
    edit.incoming = index > 1 ? 2 : 1;
    edit.mode = lane.interpolation;
    edit.tension = lane.frames[index].tension;
    return true;
}
