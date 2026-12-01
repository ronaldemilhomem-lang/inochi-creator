/*
    Copyright © 2022, Inochi2D Project
    Copyright © 2026, InochiVTuber contributors
    Distributed under the 2-Clause BSD License, see LICENSE file.

    Authors: Luna Nielsen (original parser), InochiVTuber contributors.

    Parsing extracted from creator.io.videoexport so malformed external output
    can be tested without initializing graphics or the translation subsystem.
*/
module creator.io.codeclist;

import std.algorithm.searching : countUntil;
import std.string : splitLines, strip;
import std.uni : isWhite;

struct ParsedVideoCodec {
    string tag;
    string name;
}

/// Parse `ffmpeg -codecs`; unknown/truncated rows must never be indexed blindly.
bool parseVideoCodecs(string output, out ParsedVideoCodec[] entries) {
    enum marker = " -------";
    enum nameStart = 7;
    const start = output.countUntil(marker);
    if (start == -1) return false;

    foreach (line; output[start + marker.length .. $].splitLines) {
        const row = line.strip;
        // Six capability columns and a separator precede the codec identifier.
        if (row.length <= nameStart || row[2] != 'V' || row[1] != 'E') continue;
        size_t end = nameStart;
        while (end < row.length && !isWhite(row[end])) ++end;
        if (end == nameStart || end == row.length) continue;
        entries ~= ParsedVideoCodec(row[nameStart .. end], row[end .. $].strip);
    }
    return true;
}

unittest {
    ParsedVideoCodec[] result;
    assert(parseVideoCodecs("Codecs:\n -------\n DEV.LS h264 H.264 / AVC\n .EV... png PNG image\n", result));
    assert(result.length == 2);
    assert(result[0].tag == "h264" && result[0].name == "H.264 / AVC");
    assert(result[1].tag == "png");
}

unittest {
    ParsedVideoCodec[] result;
    assert(parseVideoCodecs(" -------\n DEA.L. aac AAC\n D.V.LS decoder Decoding only\n DES... ass Subtitle\n", result));
    assert(result.length == 0);
}

unittest {
    // The original implementation raises RangeError for the first short row.
    ParsedVideoCodec[] result;
    assert(parseVideoCodecs(" -------\nX\nEV\n\n  \nDEV.LS\nDEV.LS h264\n", result));
    assert(result.length == 0);
}

unittest {
    import std.array : replicate;
    ParsedVideoCodec[] result;
    foreach (length; 0 .. 16) {
        assert(parseVideoCodecs(" -------\n" ~ "X".replicate(length), result));
        assert(result.length == 0);
    }
}

unittest {
    ParsedVideoCodec[] result = [ParsedVideoCodec("old", "previous")];
    assert(!parseVideoCodecs("Unexpected FFmpeg output", result));
    assert(result.length == 0);
    assert(parseVideoCodecs(" -------\n .EV... png Imagem com transparência\n", result));
    assert(result.length == 1 && result[0].name == "Imagem com transparência");
    assert(parseVideoCodecs(" -------\n", result));
    assert(result.length == 0);
}
