/*
    Copyright © 2026, InochiVTuber contributors
    Distributed under the 2-Clause BSD License, see LICENSE file.
    SPDX-License-Identifier: BSD-2-Clause
*/
module creator.io.exporttiming;

import std.math : ceil, round;

/// How a video export advances time.
struct ExportTiming {
    /// Frames per second of the video file
    int framerate;

    /// Seconds each video frame lasts, for both the animation and the physics
    float frametime;

    /// Amount of frames in the video file
    int frames;
}

/**
    Computes the timing of a video export.

    `framerate` is the framerate picked by the user, values below 1 follow the animation.
    `loopBegin`, `loopEnd` and `length` are in animation frames.
*/
ExportTiming incExportTiming(float timestep, int length, int loopBegin, int loopEnd, int loops, int framerate) {
    ExportTiming timing;

    // The timestep is a rounded 1/FPS, truncating here would turn 30 FPS into 29.
    int animFramerate = cast(int)round(1.0/timestep);
    if (animFramerate < 1) animFramerate = 1;

    // Video frames per animation frame
    double factor = 1;
    timing.framerate = animFramerate;
    timing.frametime = timestep;
    if (framerate >= 1 && framerate != animFramerate) {
        factor = framerate*cast(double)timestep;
        timing.framerate = framerate;
        timing.frametime = 1.0/framerate;
    }

    // Rounds up, tolerating the rounding error of the timestep.
    int toVideo(int frames) {
        return cast(int)ceil(frames*factor-0.001);
    }

    timing.frames = toVideo(loopBegin)+toVideo(loopEnd-loopBegin)*loops+toVideo(length-loopEnd);
    return timing;
}

@("follows the animation framerate without losing a frame per second")
unittest {
    foreach(fps; [12, 24, 25, 30, 50, 60, 120, 144, 240]) {
        auto t = incExportTiming(1.0/cast(float)fps, 90, 0, 90, 1, -1);
        assert(t == ExportTiming(fps, 1.0/cast(float)fps, 90));
        assert(incExportTiming(1.0/cast(float)fps, 90, 0, 90, 1, fps) == t);
    }
}

@("video lasts as long as the animation at any framerate")
unittest {
    foreach(fps; [24, 30, 60]) foreach(target; [1, 12, 15, 24, 25, 30, 60, 144, 240]) {
        // 4 seconds
        auto t = incExportTiming(1.0/cast(float)fps, fps*4, 0, fps*4, 1, target);
        assert(t.framerate == target);
        assert(t.frames == target*4);
        assert(t.frames*t.frametime > 3.999 && t.frames*t.frametime < 4.001);
    }
}

@("loops only repeat the looping part")
unittest {
    // 10 frames in, 20 looping, 30 out
    assert(incExportTiming(1.0f/30, 60, 10, 30, 3, -1).frames == 10+20*3+30);
    assert(incExportTiming(1.0f/30, 60, 10, 30, 3, 60).frames == 2*(10+20*3+30));
    assert(incExportTiming(1.0f/30, 60, 10, 30, 3, 15).frames == 5+10*3+15);
}
