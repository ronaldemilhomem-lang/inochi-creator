/*
    Copyright © 2026, InochiVTuber contributors
    SPDX-License-Identifier: BSD-2-Clause
*/
module creator.animation.timelineedit;

import inochi2d.core.animation.animation : Animation, AnimationParameterRef, Keyframe;
import std.algorithm : clamp, remove, sort;
import std.math : isFinite, pow;

/// A lane reference survives reallocation of Animation.lanes.
struct TimelineKey {
    const(AnimationParameterRef)* lane;
    int frame;
}

void selectTimelineKey(ref TimelineKey[] selection, TimelineKey key, bool extend) {
    if (!extend) {
        selection = [key];
        return;
    }
    foreach (i, selected; selection) {
        if (selected == key) {
            selection = selection.remove(i);
            return;
        }
    }
    selection ~= key;
}

enum TimelineMoveResult {
    ready,
    empty,
    outside,
    collision,
    stale
}

private struct TimelineLaneMove {
    const(AnimationParameterRef)* lane;
    Keyframe[] before, after;
}

/// Prepared changes contain their preconditions and can be applied in either direction.
struct TimelineMove {
    private TimelineLaneMove[] lanes;
    TimelineKey[] destination;

    bool apply(ref Animation animation, bool forward) const {
        if (!lanes.length) return false;
        size_t[] indices;
        Keyframe[][] updates;
        foreach (change; lanes) {
            auto index = animation.lanes.length;
            foreach (i, ref lane; animation.lanes) {
                if (lane.paramRef is change.lane) {
                    if (index != animation.lanes.length) return false;
                    index = i;
                }
            }
            if (index == animation.lanes.length) return false;
            const expected = forward ? change.before : change.after;
            const replacement = forward ? change.after : change.before;
            if (animation.lanes[index].frames != expected) return false;
            foreach (key; replacement)
                if (key.frame < 0 || key.frame >= animation.length) return false;
            indices ~= index;
            updates ~= replacement.dup;
        }
        foreach (i, index; indices) animation.lanes[index].frames = updates[i];
        return true;
    }
}

/// Validate all target lanes before exposing a change to the editor.
TimelineMoveResult planTimelineMove(ref const Animation animation, const(TimelineKey)[] selection,
                                    int delta, out TimelineMove plan) {
    if (delta == 0 || !selection.length) return TimelineMoveResult.empty;
    bool[TimelineKey] requested;
    foreach (key; selection) {
        if (key.lane is null || key in requested) return TimelineMoveResult.stale;
        requested[key] = true;
    }
    TimelineMove candidate;
    size_t moved;
    foreach (ref lane; animation.lanes) {
        auto change = TimelineLaneMove(lane.paramRef);
        foreach (i, key; lane.frames) {
            if ((TimelineKey(lane.paramRef, key.frame) in requested) is null) continue;
            const position = cast(long)key.frame + delta;
            if (key.frame < 0 || key.frame >= animation.length || position < 0 || position >= animation.length)
                return TimelineMoveResult.outside;
            if (!change.after.length) change.after = lane.frames.dup;
            change.after[i].frame = cast(int)position;
            candidate.destination ~= TimelineKey(lane.paramRef, cast(int)position);
            ++moved;
        }
        if (change.after.length) {
            change.before = lane.frames.dup;
            sort!((a,b) => a.frame < b.frame)(change.after);
            foreach (i; 1 .. change.after.length) {
                if (change.after[i - 1].frame == change.after[i].frame) return TimelineMoveResult.collision;
            }
            candidate.lanes ~= change;
        }
    }
    if (moved != selection.length) return TimelineMoveResult.stale;
    plan = candidate;
    return TimelineMoveResult.ready;
}

enum timelineMinZoom = 0.5;
enum timelineMaxZoom = 10.0;
enum timelineFrameWidth = 16.0;

struct TimelineView {
    double zoom = 1;
    double scroll = 0;
}

/// Time derives from the loaded animation's timestep. Legacy frame indices stay in the file.
double timelineSeconds(int frame, float timestep) {
    return cast(double)frame * timestep;
}

double timelineScrollLimit(int length, double viewportWidth, double zoom) {
    return length > 1 ? clamp((length - 1) * timelineFrameWidth * zoom - viewportWidth, 0, double.max) : 0;
}

TimelineView timelineZoomAt(TimelineView view, double cursorX, double viewportWidth,
                            int length, float timestep, double wheel) {
    if (length < 2 || !isFinite(timestep) || timestep <= 0 || !isFinite(wheel) || wheel == 0) return view;
    if (!isFinite(cursorX) || !isFinite(viewportWidth) || viewportWidth <= 0) return view;
    auto anchorX = clamp(cursorX, 0, viewportWidth);
    auto seconds = (view.scroll + anchorX) * timestep / (timelineFrameWidth * view.zoom);
    auto zoom = clamp(view.zoom * pow(1.2, clamp(wheel, -64, 64)), timelineMinZoom, timelineMaxZoom);
    auto scroll = seconds * (timelineFrameWidth * zoom) / timestep - anchorX;
    return TimelineView(zoom, clamp(scroll, 0, timelineScrollLimit(length, viewportWidth, zoom)));
}
