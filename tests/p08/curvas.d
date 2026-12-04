// Copyright © 2026, InochiVTuber contributors. SPDX-License-Identifier: BSD-2-Clause
module p08_curvas_test;

import creator.animation.curveedit;
import creator.animation.timelineedit : TimelineKey;
import fghj : deserializeValue;
import inochi2d;
import inochi2d.core.animation.animation;
import std.algorithm : min, max;
import std.exception : enforce;
import std.math : abs;
import std.stdio : writefln;

double clockForTest() { return 0; }

Puppet fixture() {
    auto puppet = new Puppet();
    auto parameter = new Parameter("Curva", true);
    puppet.parameters ~= parameter;
    Animation animation;
    animation.length = 30;
    animation.timestep = 1.0f / 30;
    animation.animationWeight = 1;
    animation.lanes = [
        AnimationLane(parameter.uuid, new AnimationParameterRef(parameter, 0),
            [Keyframe(0, 0), Keyframe(6, 1), Keyframe(12, 1, .8), Keyframe(18, 0), Keyframe(24, .4)],
            InterpolateMode.Cubic),
        AnimationLane(parameter.uuid, new AnimationParameterRef(parameter, 1),
            [Keyframe(0, .1), Keyframe(12, .9)], InterpolateMode.Nearest)
    ];
    puppet.getAnimations()["Animacao"] = animation;
    return puppet;
}

void checkLegacy(ref Animation animation) {
    auto lane = &animation.lanes[0];
    foreach (mode; [InterpolateMode.Nearest, InterpolateMode.Stepped, InterpolateMode.Linear,
                    InterpolateMode.Cubic, InterpolateMode.Bezier]) {
        lane.interpolation = mode;
        foreach (i; 1 .. lane.frames.length) {
            CurveEdit edit;
            enforce(prepareCurveEdit(animation, TimelineKey(lane.paramRef, lane.frames[i].frame), edit));
            auto preview = edit.preview();
            foreach (j; 0 .. 17) {
                auto frame = edit.start.frame + (edit.end.frame - edit.start.frame) * j / 16.0f;
                enforce(preview.get(frame) == lane.get(frame), "preview changed a locked SDK evaluation");
            }
        }
    }
    lane.interpolation = InterpolateMode.Stepped;
    enforce(lane.get(6) == 0 && lane.get(6.125f) == 1, "legacy constant boundary shifted");
    lane.interpolation = InterpolateMode.Nearest;
    enforce(lane.get(3) == 0 && lane.get(3.125f) == 1, "legacy nearest boundary shifted");
    lane.interpolation = InterpolateMode.Linear;
    enforce(lane.get(3) == .5f, "linear midpoint differs");
    lane.interpolation = InterpolateMode.Cubic;
    enforce(lane.get(9) == 1.125f, "legacy cubic overshoot changed");
}

double checkBezier() {
    double maxError = 0;
    foreach (from; [-2.0f, 1.0f]) {
        const to = -1.0f - from;
        foreach (i; 0 .. 9) {
            const tension = i / 8.0f;
            auto left = curveHandleValue(from, to, tension, false);
            auto right = curveHandleValue(from, to, tension, true);
            enforce(abs(curveTensionAt(from, to, left, false, 0) - tension) < 1e-6);
            enforce(abs(curveTensionAt(from, to, right, true, 0) - tension) < 1e-6);
            AnimationLane lane;
            lane.interpolation = InterpolateMode.Bezier;
            lane.frames = [Keyframe(0, from), Keyframe(64, to, tension)];
            foreach (sample; 0 .. 65) {
                const t = sample / 64.0;
                const u = 1 - t;
                const bezier = u*u*u*from + 3*u*u*t*left + 3*u*t*t*right + t*t*t*to;
                const actual = lane.get(cast(float)sample);
                maxError = max(maxError, abs(actual - bezier));
                enforce(actual >= min(from, to) && actual <= max(from, to), "tension escaped segment values");
            }
        }
    }
    enforce(maxError <= 0.000002, "SDK diverges from the linked Bézier controls");
    enforce(curveTensionAt(0, 1, -4, false, .5) == 0 && curveTensionAt(0, 1, 4, false, .5) == 1);
    enforce(curveTensionAt(1, 0, 4, false, .5) == 0 && curveTensionAt(1, 0, -4, false, .5) == 1);
    enforce(curveTensionAt(1, 1, 42, true, .5) == .5f);
    return maxError;
}

void checkEdit(Puppet puppet) {
    auto animation = "Animacao" in puppet.getAnimations();
    auto lane = &animation.lanes[0];
    auto key = TimelineKey(lane.paramRef, 12);
    const before = inToJson(*animation);
    CurveEdit edit;
    enforce(prepareCurveEdit(*animation, key, edit));
    enforce(!edit.changed && !edit.apply(*animation, true));
    edit.mode = InterpolateMode.Bezier;
    edit.tension = .25;
    enforce(inToJson(*animation) == before, "preview modified the original animation");
    enforce(edit.apply(*animation, true), "applying the draft failed");
    auto after = inToJson(*animation);
    enforce(lane.interpolation == InterpolateMode.Bezier && lane.frames[2].tension == .25f);
    enforce(animation.lanes[1].interpolation == InterpolateMode.Nearest && animation.lanes[1].frames[1].tension == .5f);
    auto loaded = inLoadINPPuppet(inWriteINPPuppetMemory(puppet));
    enforce(inToJson(loaded.getAnimations()["Animacao"]) == after, "INP lost the mode or tension");
    enforce(edit.apply(*animation, false) && inToJson(*animation) == before, "undo lost legacy values");
    enforce(edit.apply(*animation, true) && inToJson(*animation) == after, "redo changed the edit");

    auto copy = edit;
    copy.tension = float.nan;
    enforce(!copy.apply(*animation, false) && inToJson(*animation) == after, "NaN change was not refused");
    enforce(!prepareCurveEdit(*animation, TimelineKey(lane.paramRef, 0), copy), "first frame has no previous segment");
    enforce(!prepareCurveEdit(*animation, TimelineKey(lane.paramRef, 11), copy), "missing key accepted");
    enforce(prepareCurveEdit(*animation, key, copy));
    copy.tension = 1.25;
    enforce(!copy.apply(*animation, true) && inToJson(*animation) == after, "out of range change applied");
    lane.frames[2].value = .3;
    auto changed = inToJson(*animation);
    enforce(!edit.apply(*animation, false) && inToJson(*animation) == changed, "undo replaced a newer change");

    lane.interpolation = InterpolateMode.Cubic;
    lane.frames[2].tension = 1.5;
    const legacy = inToJson(*animation);
    enforce(prepareCurveEdit(*animation, key, copy), "legacy curve should remain editable");
    copy.mode = InterpolateMode.Bezier;
    enforce(!copy.apply(*animation, true) && inToJson(*animation) == legacy, "inherited tension bypassed Bézier limits");
    copy.tension = 1;
    enforce(copy.apply(*animation, true) && copy.apply(*animation, false) && inToJson(*animation) == legacy,
            "undo did not preserve the legacy tension");
}

void main() {
    inSetTimingFunc(&clockForTest);
    inRegisterNodeType!Node;
    inParameterSetFactory((data) {
        auto parameter = new Parameter();
        data.deserializeValue(parameter);
        return parameter;
    });
    auto model = fixture();
    checkLegacy(model.getAnimations()["Animacao"]);
    auto error = checkBezier();
    checkEdit(model);
    writefln(`{"legacy_sample_comparisons":340,"bezier_samples":1170,"max_error":%.10g,"handle_roundtrips":36,"inp_roundtrips":1,"undo_redo":true,"refusals":6}`, error);
}
