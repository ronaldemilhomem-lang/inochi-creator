// Copyright © 2026, InochiVTuber contributors. SPDX-License-Identifier: BSD-2-Clause
module p09_comparacao;

import bindbc.loader : SharedLib, bindSymbol, invalidHandle, load, unload;
import inmath : vec2;
import inochi2d;
import std.algorithm : max;
import std.datetime.stopwatch : AutoStart, StopWatch;
import std.exception : enforce;
import std.json : JSONValue;
import std.math : abs, hypot, isFinite, PI, sin, sqrt;
import std.stdio : writeln;
import std.string : toStringz;

enum ticksPerSecond = 120;
enum pixelsPerMeter = 1000;
enum commonSampleTicks = 40;
enum gapTicks = 1000 * ticksPerSecond;
enum parameterLimit = 1.0;

struct Config {
    float length = 0.10;
    float gravity = 9.8;
    float frequency = 3;
    float angleDamping = 0.5;
    float lengthDamping = 0.5;
}
struct Sample {
    float x = 0;
    float y = 0;
    double magnitude() const { return hypot(cast(double)x, cast(double)y); }
    double relativeLengthError() const { return abs(hypot(cast(double)x, 1.0 - y) - 1); }
    bool outside() const { return abs(x) > parameterLimit || abs(y) > parameterLimit; }
    JSONValue report() const { return JSONValue([x, y]); }
}
static assert(Config.sizeof == 20 && Sample.sizeof == 8);

struct PilotApi {
    SharedLib lib;
    extern(C) {
        uint function() versionNumber;
        int function(uint, const(Config)*, void**) create;
        int function(void*, uint, float, float, Sample*) advance;
        int function(void*, float, float) reset;
        void function(void*) destroy;
    }
    void open(string filename) {
        lib = load(filename.toStringz);
        enforce(lib != invalidHandle, "failed to load the pinned pilot library");
        bindSymbol(lib, cast(void**)&versionNumber, "p09_abi_version");
        bindSymbol(lib, cast(void**)&create, "p09_create");
        bindSymbol(lib, cast(void**)&advance, "p09_advance");
        bindSymbol(lib, cast(void**)&reset, "p09_reset");
        bindSymbol(lib, cast(void**)&destroy, "p09_destroy");
        enforce(versionNumber && versionNumber() == 1 && create && advance && reset && destroy, "incorrect P09 C ABI");
    }
}

private double clockValue = 0;
private double clockForTest() { return clockValue; }

abstract class Solver {
    abstract Sample advance(uint ticks, Sample anchorPx);
    abstract void reset(Sample anchorPx);
    void close() {}
}

class SdkSolver : Solver {
    private Puppet puppet;
    private Node anchor;
    private SimplePhysics driver;
    private Parameter parameter;

    this(bool spring, Config config) {
        puppet = new Puppet();
        puppet.physics.pixelsPerMeter = pixelsPerMeter;
        puppet.physics.gravity = config.gravity;
        anchor = new Node(puppet.root);
        driver = new SimplePhysics(anchor);
        driver.length = config.length * pixelsPerMeter;
        driver.frequency = config.frequency;
        driver.angleDamping = config.angleDamping;
        driver.lengthDamping = config.lengthDamping;
        driver.modelType = spring ? PhysicsModel.SpringPendulum : PhysicsModel.Pendulum;
        driver.mapMode = ParamMapMode.XY;
        parameter = new Parameter("p09", true);
        parameter.min = vec2(-1);
        parameter.max = vec2(1);
        puppet.parameters ~= parameter;
        driver.param = parameter;
        puppet.rescanNodes();
        reset(Sample());
    }

    private void place(Sample at) {
        anchor.localTransform.translation.x = at.x;
        anchor.localTransform.translation.y = at.y;
        anchor.transformChanged();
    }
    override Sample advance(uint ticks, Sample anchorPx) {
        place(anchorPx);
        clockValue += ticks / cast(double)ticksPerSecond;
        inUpdate();
        puppet.update();
        return Sample(parameter.value.x, parameter.value.y);
    }
    override void reset(Sample anchorPx) {
        place(anchorPx);
        clockValue = 0;
        inUpdate();
        driver.prevAnchorSet = false;
        driver.reset();
        puppet.update();
    }
}

class CandidateSolver : Solver {
    private PilotApi* api;
    private void* state;
    this(PilotApi* api, uint model, Config config) {
        this.api = api;
        enforce(api.create(model, &config, &state) == 0 && state, "could not create candidate scene");
    }
    override Sample advance(uint ticks, Sample anchorPx) {
        Sample sample;
        const result = api.advance(state, ticks, anchorPx.x / pixelsPerMeter, anchorPx.y / pixelsPerMeter, &sample);
        enforce(result == 0, "candidate step failed");
        return sample;
    }
    override void reset(Sample anchorPx) {
        enforce(api.reset(state, anchorPx.x / pixelsPerMeter, anchorPx.y / pixelsPerMeter) == 0, "candidate reset failed");
    }
    override void close() {
        api.destroy(state);
        state = null;
    }
}

struct Cadence {
    string name;
    uint[] stepTicks;
}
private immutable Cadence[] cadences = [
    Cadence("120", [1u]), Cadence("60", [2u]), Cadence("30", [4u]),
    Cadence("24", [5u]), Cadence("15", [8u]), Cadence("variable", [1u, 3u])
];

struct Measurements {
    Sample[] samples;
    double peak = 0;
    double lastHalfSecond = 0;
    double lengthError = 0;
    uint framesOutside = 0;
    uint updates = 0;
    long durationUs;

    void record(Sample value, bool inLastHalfSecond) {
        enforce(isFinite(value.x) && isFinite(value.y), "nonfinite solver output");
        peak = max(peak, value.magnitude);
        lengthError = max(lengthError, value.relativeLengthError);
        if (inLastHalfSecond) lastHalfSecond = max(lastHalfSecond, value.magnitude);
        framesOutside += value.outside;
        ++updates;
    }
    JSONValue report(const(Sample)[] reference) const {
        enforce(samples.length == reference.length && samples.length > 0, "sample clock mismatch");
        double squared = 0;
        double largest = 0;
        foreach (i, value; samples) {
            double distance = hypot(cast(double)value.x - reference[i].x, cast(double)value.y - reference[i].y);
            squared += distance * distance;
            largest = max(largest, distance);
        }
        return JSONValue([
            "samples": JSONValue(samples.length), "updates": JSONValue(updates), "peak": JSONValue(peak),
            "last_half_s_peak": JSONValue(lastHalfSecond), "max_relative_length_error": JSONValue(lengthError),
            "frames_outside": JSONValue(framesOutside), "max_delta_vs_120": JSONValue(largest),
            "rms_vs_120": JSONValue(sqrt(squared / samples.length)),
            "duration_us": JSONValue(durationUs)
        ]);
    }
}

Measurements motion(Solver solver, const(Cadence) cadence, bool periodic) {
    solver.reset(Sample());
    Measurements measured;
    auto totalTicks = (periodic ? 4 : 6) * ticksPerSecond;
    auto timer = StopWatch(AutoStart.yes);
    uint elapsed = 0;
    for (size_t i = 0; elapsed < totalTicks; ++i) {
        auto dt = cadence.stepTicks[i % cadence.stepTicks.length];
        elapsed += dt;
        const t = elapsed / cast(double)ticksPerSecond;
        auto anchor = periodic
            ? Sample(cast(float)(40 * sin(2 * PI * t)), cast(float)(15 * sin(4 * PI * t)))
            : Sample(50, 0);
        auto value = solver.advance(dt, anchor);
        measured.record(value, elapsed > totalTicks - ticksPerSecond / 2);
        if (elapsed % commonSampleTicks == 0) measured.samples ~= value;
    }
    enforce(elapsed == totalTicks && measured.samples.length == totalTicks / commonSampleTicks);
    measured.durationUs = timer.peek.total!"usecs";
    return measured;
}

JSONValue jump(Solver solver, bool resetAtJump) {
    solver.reset(Sample());
    auto anchor = Sample(1_000_000, 0);
    solver.advance(2, Sample());
    if (resetAtJump) solver.reset(anchor);
    Measurements measured;
    Sample atTwoSeconds, atTwentySeconds;
    foreach (i; 1 .. 1201) {
        auto sample = solver.advance(2, anchor);
        measured.record(sample, i > 1170);
        if (i == 120) atTwoSeconds = sample;
        if (i == 1200) atTwentySeconds = sample;
    }
    if (resetAtJump) enforce(measured.peak < 0.01, "explicit reset did not recover from a jump");
    return JSONValue([
        "peak": JSONValue(measured.peak), "frames_outside": JSONValue(measured.framesOutside),
        "at_2s": atTwoSeconds.report, "at_20s": atTwentySeconds.report,
    ]);
}

JSONValue pause(Solver solver) {
    solver.reset(Sample());
    const anchor = Sample(50, 0);
    solver.advance(2, anchor);
    auto timer = StopWatch(AutoStart.yes);
    auto raw = solver.advance(gapTicks, anchor);
    const elapsed = timer.peek.total!"usecs";
    enforce(isFinite(raw.x) && isFinite(raw.y), "nonfinite after a gap");
    auto idle = solver.advance(0, anchor);
    const zeroDelta = hypot(cast(double)idle.x - raw.x, cast(double)idle.y - raw.y);
    enforce(zeroDelta < 1e-5, "zero duration changed the state");
    solver.reset(anchor);
    auto restarted = solver.advance(2, anchor);
    auto moved = solver.advance(2, Sample(100, 0));
    enforce(restarted.magnitude < 0.01 && moved.magnitude > 0.05, "reset left the solver unresponsive");
    return JSONValue([
        "pause_us": JSONValue(elapsed), "raw": raw.report, "after_reset": restarted.report,
        "response_after_reset": moved.report, "zero_delta": JSONValue(zeroDelta)
    ]);
}

JSONValue evaluate(Solver solver, const Measurements sdkStep, const Measurements sdkMotion) {
    auto stepReference = motion(solver, cadences[0], false);
    auto periodicReference = motion(solver, cadences[0], true);
    JSONValue[string] rates;
    foreach (cadence; cadences) {
        auto step = motion(solver, cadence, false);
        auto periodic = motion(solver, cadence, true);
        enforce(step.peak > 0.05, "failed to respond to an ordinary anchor movement");
        rates[cadence.name] = JSONValue(["step_50px": step.report(stepReference.samples),
                                        "periodic_xy": periodic.report(periodicReference.samples)]);
    }
    const reproducible = motion(solver, cadences[1], false).samples == motion(solver, cadences[1], false).samples;
    enforce(reproducible, "repeat did not produce the same sampled trajectory");
    return JSONValue([
        "rates": JSONValue(rates), "pause_1000s": pause(solver), "jump_1m_px": jump(solver, false),
        "jump_reset": jump(solver, true), "repeat_60fps_identical": JSONValue(reproducible),
        "step_120fps_vs_sdk": stepReference.report(sdkStep.samples),
        "motion_120fps_vs_sdk": periodicReference.report(sdkMotion.samples),
    ]);
}

void checkAbi(ref PilotApi api) {
    const config = Config();
    void* state;
    enforce(api.create(99, &config, &state) == -1 && state is null);
    enforce(api.create(0, &config, null) == -1);
    const legacy = Config(.1, 9.8, 1, .5, .5);
    enforce(api.create(1, &legacy, &state) == -1 && state is null, "XPBD cannot map the legacy spring rest length");
    enforce(api.create(3, &legacy, &state) == -1 && state is null, "Box2D cannot map the legacy spring rest length");
    enforce(api.create(0, &config, &state) == 0);
    scope(exit) api.destroy(state);
    Sample before, after;
    enforce(api.advance(state, 0, 0, 0, &before) == 0);
    enforce(api.advance(state, 2, float.nan, 0, &after) == -1);
    enforce(api.reset(state, 2001, 0) == -1);
    enforce(api.advance(state, 2, 0, 0, null) == -1);
    enforce(api.advance(state, 0, 0, 0, &after) == 0 && after == before, "rejected call changed the scene");
}

void main(string[] args) {
    enforce(args.length == 2, "pass the path to the pilot shared library");
    PilotApi api;
    api.open(args[1]);
    scope(exit) unload(api.lib);
    checkAbi(api);
    inSetTimingFunc(&clockForTest);
    const config = Config();
    const names = ["sdk_rigid", "sdk_spring", "pbd_rigid", "xpbd_spring", "box2d_rigid", "box2d_spring"];
    Measurements[2] sdkSteps, sdkMotions;
    foreach (i; 0 .. 2) {
        auto sdk = new SdkSolver(i == 1, config);
        sdkSteps[i] = motion(sdk, cadences[0], false);
        sdkMotions[i] = motion(sdk, cadences[0], true);
    }
    JSONValue[string] comparisons;
    foreach (i, name; names) {
        Solver solver = i < 2 ? cast(Solver)new SdkSolver(i == 1, config)
                              : new CandidateSolver(&api, cast(uint)(i - 2), config);
        scope(exit) solver.close();
        comparisons[name] = evaluate(solver, sdkSteps[i % 2], sdkMotions[i % 2]);
    }
    auto legacy = jump(new SdkSolver(true, Config(.1, 9.8, 1, .5, .5)), false);
    auto sample = legacy["at_2s"].array;
    enforce(abs(sample[0].floating) > 1 || abs(sample[1].floating) > 1, "Q02 default spring diagnostic changed");
    auto result = JSONValue([
        "schema_version": JSONValue(1), "length_m": JSONValue(config.length), "gravity": JSONValue(config.gravity),
        "frequency_hz": JSONValue(config.frequency), "angle_damping": JSONValue(config.angleDamping),
        "length_damping": JSONValue(config.lengthDamping), "candidate_ticks_per_second": JSONValue(ticksPerSecond),
        "common_sample_ticks": JSONValue(commonSampleTicks), "abi_rejected_calls": JSONValue(7),
        "legacy_spring_1hz_jump": legacy, "engines": JSONValue(comparisons)
    ]);
    writeln(result.toPrettyString);
}
