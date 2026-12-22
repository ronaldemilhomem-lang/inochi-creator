/*
    Copyright © 2026, InochiVTuber contributors
    Distributed under the 2-Clause BSD License, see LICENSE file.

    Authors: InochiVTuber contributors.
*/
module creator.io.modeldata;

import std.bitmanip : bigEndianToNative;
import std.exception : enforce;
import std.json : parseJSON;

/**
    Checks that the bytes of a .inx or .inp are a complete model, so that a broken one never
    replaces a good file. It reads the structure and the JSON, not the pixels of the textures.
*/
void incCheckModelData(const(ubyte)[] data) {
    const(ubyte)[] take(size_t length) {
        enforce(length <= data.length, "The model is incomplete");
        auto part = data[0..length];
        data = data[length..$];
        return part;
    }
    uint takeLength() {
        ubyte[4] bytes = take(4)[0..4];
        return bigEndianToNative!uint(bytes);
    }

    enforce(take(8) == cast(const(ubyte)[])"TRNSRTS\0", "The model has no header");
    parseJSON(cast(const(char)[])take(takeLength()));

    enforce(take(8) == cast(const(ubyte)[])"TEX_SECT", "The model has no textures section");
    foreach (i; 0..takeLength()) {
        uint length = takeLength();
        take(1);
        take(length);
    }

    if (data.length == 0) return;
    enforce(take(8) == cast(const(ubyte)[])"EXT_SECT", "The model has unknown data at the end");
    foreach (i; 0..takeLength()) {
        take(takeLength());
        take(takeLength());
    }
    enforce(data.length == 0, "The model has unknown data at the end");
}
