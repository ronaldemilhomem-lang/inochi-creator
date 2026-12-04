// Copyright © 2026, InochiVTuber contributors. SPDX-License-Identifier: BSD-2-Clause
// Exercises the same timeline operations as the editor, linked to the locked SDK.
module p07_timeline_test;

import creator.animation.timelineedit;
import fghj : deserializeValue;
import inochi2d;
import inochi2d.core.animation.animation;
import inochi2d.core.animation.player;
import std.exception : enforce;
import std.math : abs;
import std.stdio : writeln;

double clockForTest() { return 0; }

Puppet fixture(float fps) {
    auto puppet = new Puppet();
    auto parameter = new Parameter("LipOpen", true);
    puppet.parameters ~= parameter;
    Animation animation;
    animation.timestep = 1 / fps;
    animation.length = 125;
    animation.leadIn = 2;
    animation.leadOut = 90;
    animation.additive = true;
    animation.animationWeight = .3;
    animation.lanes = [
        AnimationLane(parameter.uuid, new AnimationParameterRef(parameter, 0),
            [Keyframe(2, .15, .4), Keyframe(3, .25, .8), Keyframe(58, .75, .1)],
            InterpolateMode.Cubic),
        AnimationLane(parameter.uuid, new AnimationParameterRef(parameter, 1),
            [Keyframe(4, .9, .2), Keyframe(62, .1, .7)], InterpolateMode.Linear)
    ];
    puppet.getAnimations()["Animacao legada"] = animation;
    return puppet;
}

void checkRate(float fps) {
    auto puppet = fixture(fps);
    auto load = inLoadINPPuppet(inWriteINPPuppetMemory(puppet));
    auto player = new AnimationPlayer(load);
    auto playback = player.createOrGet("Animacao legada");
    enforce(playback !is null, "legacy animation missing");
    auto animation = playback.animation;
    const original = inToJson(*animation);
    enforce(original == inToJson(puppet.getAnimations()["Animacao legada"]), "legacy animation load changed its data");
    TimelineKey[] keys;
    auto x = animation.lanes[0].paramRef;
    auto y = animation.lanes[1].paramRef;
    selectTimelineKey(keys, TimelineKey(x, 2), false);
    selectTimelineKey(keys, TimelineKey(x, 3), true);
    selectTimelineKey(keys, TimelineKey(y, 4), true);
    selectTimelineKey(keys, TimelineKey(y, 4), true);
    enforce(keys.length == 2, "Ctrl selection toggle failed");
    selectTimelineKey(keys, TimelineKey(y, 4), true);

    TimelineMove move;
    enforce(planTimelineMove(*animation, keys, 1, move) == TimelineMoveResult.ready, "move not planned");
    enforce(inToJson(*animation) == original, "planning modified the source");
    enforce(move.apply(*animation, true), "could not commit move");
    enforce(animation.lanes[0].frames == [Keyframe(3, .15, .4), Keyframe(4, .25, .8), Keyframe(58, .75, .1)]
            && animation.lanes[1].frames == [Keyframe(5, .9, .2), Keyframe(62, .1, .7)], "group change differs");
    const edited = inToJson(*animation);
    auto loadedEdited = inLoadINPPuppet(inWriteINPPuppetMemory(load));
    enforce(inToJson(loadedEdited.getAnimations()["Animacao legada"]) == edited, "edited animation did not reload");
    enforce(move.apply(*animation, false) && inToJson(*animation) == original, "undo did not restore every field");
    enforce(move.apply(*animation, true) && inToJson(*animation) == edited, "redo changed restored target");
    playback.seek(62);
    enforce(playback.frame == 62 && abs(playback.hframe - 62) <= 0.00002, "SDK seek mismatch");
    enforce(abs(timelineSeconds(playback.frame, animation.timestep) - 62.0 / fps) <= 0.000001, "timeline seconds mismatch");
    enforce(move.destination == [TimelineKey(x, 3), TimelineKey(x, 4), TimelineKey(y, 5)], "moved selection is stale");
}

void checkRefusals() {
    auto puppet = fixture(24);
    auto animation = "Animacao legada" in puppet.getAnimations();
    auto x = animation.lanes[0].paramRef;
    auto y = animation.lanes[1].paramRef;
    const original = inToJson(*animation);
    TimelineMove move;
    enforce(planTimelineMove(*animation, [TimelineKey(x, 2), TimelineKey(y, 4)], 1, move) == TimelineMoveResult.collision,
            "collision should refuse every selected key");
    enforce(planTimelineMove(*animation, [TimelineKey(x, 2)], -3, move) == TimelineMoveResult.outside,
            "negative frame should be refused");
    enforce(planTimelineMove(*animation, [TimelineKey(y, 62)], int.max, move) == TimelineMoveResult.outside,
            "overflowing target should be refused");
    enforce(planTimelineMove(*animation, [TimelineKey(x, 120)], 1, move) == TimelineMoveResult.stale,
            "deleted key should be refused");
    enforce(inToJson(*animation) == original && !move.apply(*animation, true), "refused move left partial changes");

    enforce(planTimelineMove(*animation, [TimelineKey(x, 2), TimelineKey(y, 4)], 2, move) == TimelineMoveResult.ready);
    animation.lanes[1].frames[0].value = .625;
    const modified = inToJson(*animation);
    enforce(!move.apply(*animation, true) && inToJson(*animation) == modified,
            "stale action overwrote a newer change");
}

void checkZoom() {
    const cursor = 232.0;
    const initial = TimelineView(1.0, 800.0);
    foreach (float timestep; [1.0f / 24, 1.0f / 30, 1.0f / 120, 1001.0f / 30000]) {
        auto view = timelineZoomAt(initial, cursor, 660, 1800, timestep, 2);
        auto timeBefore = (initial.scroll + cursor) / (16 * initial.zoom) * timestep;
        auto timeAfter = (view.scroll + cursor) / (16 * view.zoom) * timestep;
        enforce(abs(timeBefore - timeAfter) < 1e-11 && view.zoom > initial.zoom, "zoom moved the frame below the cursor");
        enforce(timelineZoomAt(initial, cursor, 660, 1800, timestep, 1000).zoom == timelineMaxZoom, "upper zoom bound");
        enforce(timelineZoomAt(initial, cursor, 660, 1800, timestep, -1000).zoom == timelineMinZoom, "lower zoom bound");
    }
    enforce(timelineZoomAt(TimelineView(), 1, 660, 2, 1.0f / 30, -1).scroll == 0, "negative scroll for short content");
}

void main(string[] args) {
    inSetTimingFunc(&clockForTest);
    inRegisterNodeType!Node;
    inParameterSetFactory((data) {
        auto parameter = new Parameter();
        data.deserializeValue(parameter);
        return parameter;
    });
    foreach (rate; [24.0f, 30.0f, 60.0f, 120.0f, 30000.0f / 1001]) checkRate(rate);
    checkRefusals();
    checkZoom();
    if (args.length == 2) {
        import std.file : write;
        write(args[1], inWriteINPPuppetMemory(fixture(24)));
    }
    writeln(q{{"sdk_rate_cases":5, "legacy_roundtrips":5, "edited_roundtrips":5, "undo_redo_cases":5,
               "atomic_refusals":5, "zoom_rate_cases":4}});
}
