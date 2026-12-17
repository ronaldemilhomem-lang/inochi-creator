const {test} = require("node:test");
const assert = require("node:assert/strict");
const T = require("../../tools/p16/timeline.js");
const original = () => T.load({
    schema_version: 1, duration: 481 / 16000, mouthCues: [
        {start: 0, end: 160 / 16000, value: "A"},
        {start: 160 / 16000, end: 320 / 16000, value: "D"},
        {start: 320 / 16000, end: 481 / 16000, value: "X"},
    ]
});
test("precise sample boundaries and final partial frame", () => {
    const t = original();
    for (const [n, shape] of [[0,"A"], [159,"A"], [160,"D"], [319,"D"],
        [320,"X"], [480,"X"], [481,"X"]])
        assert.equal(T.shapeAt(t, n / T.RATE), shape);
    assert.equal(T.indexAt(t, 481/T.RATE), -1);
    assert.equal(T.indexAt(t, -1), -1);
    assert.equal(T.indexAt(t, NaN), -1);
});
test("shape change, boundary edit, split, merge and exact JSON round-trip", () => {
    const old = original();
    let t = T.edit(old, 0, "shape", "F");
    t = T.edit(t, 0, "boundary", 200);
    t = T.edit(t, 1, "split", 250);
    t = T.edit(t, 2, "shape", "B");
    assert.equal(T.shapeAt(t, 250/T.RATE), "B");
    t = T.edit(t, 2, "merge");
    assert.deepEqual(T.load(JSON.parse(JSON.stringify(T.exportTrack(t)))), t);
    assert.equal(old.cues[0].end, 160);
    assert.equal(old.cues[0].value, "A");
    assert.equal(t.cues.at(-1).end, 481);
});
test("invalid edits and inconsistent tracks are rejected without mutation", () => {
    const t = original(), snapshot = JSON.stringify(t);
    for (const [i, a, v] of [[0,"shape","Z"], [0,"boundary",320], [0,"boundary",0],
        [2,"boundary",400], [1,"split",160], [1,"split",200.5], [2,"merge"]])
        assert.throws(() => T.edit(t,i,a,v));
    assert.equal(JSON.stringify(t),snapshot);
    const bad = T.exportTrack(t);
    bad.mouthCues[1].start = 0.0125;
    assert.throws(() => T.load(bad));
    assert.throws(() => T.load(T.exportTrack(t), 1));
});
test("one-hour simulated audio clock; delayed renders, pause, seek, loop", () => {
    const seconds = 3600, total = seconds * T.RATE;
    const track = T.load({schema_version: 1,duration: seconds,
        mouthCues: Array.from({length: seconds}, (_, i) => ({
            start: i, end: i+1, value: i % 2 ? "A" : "D"
        }))});
    for (let i = 0; i < seconds; i++) {
        const position = i*T.RATE + (i*7919)%T.RATE;
        assert.equal(T.indexAt(track, position/T.RATE),i);
        // Paused clock: repeated requests cannot advance the mouth.
        assert.equal(T.indexAt(track, position/T.RATE),i);
    }
    for (const [n, i] of [[total-1,3599], [0,0], [32*T.RATE,32], [5*T.RATE,5],
        [total,-1], [0,0]]) assert.equal(T.indexAt(track,n/T.RATE),i);
});

test("same WAV sample contract as Python", () => {
    for (const [name, valid, start, end, duration] of require("./sample_cases.json")) {
        const load = () => T.load({schema_version: 1, duration,
            mouthCues: [{start, end, value: "X"}]});
        if (valid) assert.equal(load().total, Math.round(duration * T.RATE), name);
        else assert.throws(load, Error, name);
    }
});
