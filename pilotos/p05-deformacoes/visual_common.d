// Copyright (c) 2026 InochiVTuber contributors. SPDX-License-Identifier: BSD-2-Clause
// Shared SDK test helpers extracted unchanged from visual_host.d.
module visual_common;
import inochi2d;
import std.exception : enforce;
import std.file : write;
import std.json;
import std.math : abs, isFinite;

double fixedClock() { return 0; }
double number(JSONValue v) {
    double n;
    if (v.type == JSONType.float_) n = v.floating;
    else if (v.type == JSONType.integer) n = v.integer;
    else if (v.type == JSONType.uinteger) n = v.uinteger;
    else throw new Exception("expected number");
    enforce(n.isFinite && abs(n) <= 1e6, "invalid number");
    return n;
}
vec2 point(JSONValue v) {
    enforce(v.type == JSONType.array && v.array.length == 2, "point shape");
    return vec2(cast(float)number(v[0]), cast(float)number(v[1]));
}
string identifier(JSONValue v) {
    auto s = v.str;
    enforce(s.length > 0 && s.length <= 100, "identifier length");
    foreach (c; s) enforce(c >= 'a' && c <= 'z' || c >= 'A' && c <= 'Z'
                          || c >= '0' && c <= '9' || c == '-', "unsafe identifier");
    return s;
}
Part findPart(Puppet p, uint uuid) {
    foreach (part; p.findNodesType!Part(p.root)) if (part.uuid == uuid) return part;
    throw new Exception("Part absent");
}
void capture(Puppet p, string path, vec2 center, float zoom) {
    p.update();
    inGetCamera().position = -center;
    inGetCamera().scale = vec2(zoom, zoom);
    inBeginScene();
    p.draw();
    inEndScene();
    auto data = new ubyte[inViewportDataLength()];
    inDumpViewport(data);
    write(path, data);
}
