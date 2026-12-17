/* Sample-indexed editing for the P16 offline review, WAV 16 kHz. */
(function (root) {
    "use strict";
    const RATE = 16000;
    const SHAPES = "ABCDEFGHX".split("");
    const sample = seconds => {
        if (!Number.isFinite(seconds) || seconds < 0) throw new Error("Tempo inválido.");
        const n = Math.round(seconds * RATE);
        if (!Number.isSafeInteger(n) || Math.abs(n / RATE - seconds) > 1e-6)
            throw new Error("Fronteira fora da grade de amostras.");
        return n;
    };
    function load(track, expectedDuration) {
        if (track?.schema_version !== 1 || !Array.isArray(track.mouthCues) ||
            !track.mouthCues.length) throw new Error("Trilha inválida.");
        const total = sample(track.duration);
        if (total <= 0 || (expectedDuration !== undefined && total !== sample(expectedDuration)))
            throw new Error("Trilha incompatível com o áudio.");
        let end = 0;
        const cues = track.mouthCues.map(cue => {
            const start = sample(cue.start), stop = sample(cue.end);
            if (start !== end || stop <= start || stop > total || !SHAPES.includes(cue.value))
                throw new Error("Intervalo ou visema inválido.");
            end = stop;
            return {start, end: stop, value: cue.value};
        });
        if (end !== total) throw new Error("Trilha incompleta.");
        return {total, cues};
    }
    function exportTrack(timeline) {
        return {schema_version: 1, method: "manual", duration: timeline.total / RATE,
                mouthCues: timeline.cues.map(cue => ({
                    start: cue.start / RATE, end: cue.end / RATE, value: cue.value
                }))};
    }
    // Use reported audio position, never accumulate elapsed animation frames.
    // Half-open intervals: a boundary selects the following cue.
    function indexAt(timeline, seconds) {
        if (!Number.isFinite(seconds) || seconds < 0) return -1;
        const position = Math.floor(seconds * RATE + 1e-7);
        if (position >= timeline.total) return -1;
        let lo = 0, hi = timeline.cues.length;
        while (lo < hi) {
            const mid = Math.floor((lo + hi) / 2);
            if (timeline.cues[mid].end <= position) lo = mid + 1;
            else hi = mid;
        }
        return lo < timeline.cues.length ? lo : -1;
    }
    function shapeAt(timeline, seconds) {
        return timeline.cues[indexAt(timeline, seconds)]?.value ?? "X";
    }
    function edit(timeline, index, action, value) {
        if (!Number.isInteger(index) || index < 0 || index >= timeline.cues.length)
            throw new Error("Selecione um intervalo.");
        const cues = timeline.cues.map(cue => ({...cue}));
        const cue = cues[index], next = cues[index + 1];
        if (action === "shape") {
            if (!SHAPES.includes(value)) throw new Error("Visema inválido.");
            cue.value = value;
        } else if (action === "boundary") {
            if (!next || !Number.isSafeInteger(value) || value <= cue.start || value >= next.end)
                throw new Error("A fronteira precisa ficar entre os intervalos vizinhos.");
            cue.end = next.start = value;
        } else if (action === "split") {
            if (!Number.isSafeInteger(value) || value <= cue.start || value >= cue.end)
                throw new Error("A divisão precisa ficar dentro do intervalo.");
            cues.splice(index + 1, 0, {start: value, end: cue.end, value: cue.value});
            cue.end = value;
        } else if (action === "merge") {
            if (!next) throw new Error("Não existe um intervalo seguinte.");
            cue.end = next.end;
            cues.splice(index + 1, 1);
        } else throw new Error("Operação desconhecida.");
        return {total: timeline.total, cues};
    }
    const api = {RATE, SHAPES, load, exportTrack, indexAt, shapeAt, edit};
    if (typeof module === "object" && module.exports) module.exports = api;
    else root.P16Timeline = api;
})(globalThis);
