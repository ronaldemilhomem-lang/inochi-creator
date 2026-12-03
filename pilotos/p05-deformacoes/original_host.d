// Copyright (c) 2026 InochiVTuber contributors. SPDX-License-Identifier: BSD-2-Clause
// Calls the pinned SDK directly. Does not implement a weight solver or bone runtime.
module p05_original;
import inochi2d;
import inochi2d.core.nodes.defstack : Deformation;
import std.conv : to;
import std.datetime.stopwatch : AutoStart, StopWatch;
import std.math : isFinite, abs;
import std.stdio;
import std.string : split;

string[] tokens;
size_t cursor;
string token() {
    if (cursor == tokens.length) throw new Exception("truncated input");
    return tokens[cursor++];
}
uint count(uint limit) {
    auto s = token();
    foreach (c; s) if (c < '0' || c > '9') throw new Exception("invalid count");
    auto n = s.to!ulong;
    if (n > limit) throw new Exception("count limit");
    return cast(uint)n;
}
double number() {
    auto n = token().to!double;
    if (!isFinite(n) || abs(n) > 1e6) throw new Exception("invalid number");
    return n;
}
int main() {
    try {
        ubyte[] input;
        ubyte[4096] chunk;
        while (true) {
            auto got = stdin.rawRead(chunk[]);
            if (!got.length) break;
            if (input.length+got.length > 1048576) throw new Exception("input byte limit");
            input ~= got;
        }
        tokens = (cast(string)input).split();
        if (token() != "P05_INPUT_V1") throw new Exception("protocol version");
        auto n=count(1024), f=count(4096), h=count(16);
        auto alpha=number();
        if (n<3 || f<1 || h<1 || alpha<0 || alpha>1) throw new Exception("input counts/blend");
        MeshData data;
        data.origin=vec2(3,-2); // Nonzero sentinel; coordinates are mesh-local.
        foreach (i;0..n) {
            auto x=number(), y=number();
            data.vertices ~= vec2(cast(float)x,cast(float)y);
            data.uvs ~= vec2(cast(float)x/8,cast(float)y/8);
        }
        foreach (i;0..f*3) data.indices ~= cast(ushort)count(n-1);
        foreach (i;0..f) {
            auto a=data.vertices[data.indices[3*i]],b=data.vertices[data.indices[3*i+1]],c=data.vertices[data.indices[3*i+2]];
            if (abs((b.x-a.x)*(c.y-a.y)-(b.y-a.y)*(c.x-a.x))<=1e-12)
                throw new Exception("invalid rest face");
        }
        bool[] anchored = new bool[n];
        foreach (i;0..h) {
            auto b=count(n-1);
            if (anchored[b]) throw new Exception("duplicate handle");
            anchored[b]=true;
        }
        foreach (i;0..h*6) number(); // Affines are evaluated by the scalar reference.
        double[][] weights = new double[][](n,h);
        foreach (i;0..n) {
            double sum=0;
            foreach (j;0..h) {
                auto w=number();
                if (w<0 || w>1) throw new Exception("invalid manual weight");
                weights[i][j]=w; sum+=w;
            }
            if (abs(sum-1)>.001) throw new Exception("manual weights do not sum to one");
        }
        vec2[] offsets;
        foreach (i;0..n) {
            auto x=number(),y=number();
            offsets ~= vec2(cast(float)x,cast(float)y);
        }
        if (cursor != tokens.length) throw new Exception("trailing input");
        auto sourceJson=inToJson(data);
        auto setup=StopWatch(AutoStart.yes);
        auto deformation=Deformation(offsets);
        auto setupNs=setup.peek.total!"nsecs";
        auto evaluation=StopWatch(AutoStart.yes);
        auto scaled=deformation*cast(float)alpha;
        auto posed=data.copy();
        foreach (i;0..n) posed.vertices[i]+=scaled.vertexOffsets[i];
        auto evaluationNs=evaluation.peek.total!"nsecs";
        auto serde=StopWatch(AutoStart.yes);
        auto restored=inLoadJsonDataFromMemory!MeshData(inToJson(posed));
        auto savedDeformation=inLoadJsonDataFromMemory!Deformation(inToJson(scaled));
        if (inToJson(savedDeformation)!=inToJson(scaled) || inToJson(data)!=sourceJson ||
            restored.vertices != posed.vertices || restored.uvs != data.uvs || restored.indices != data.indices || restored.origin != data.origin)
            throw new Exception("SDK JSON/source invariant");
        auto serdeNs=serde.peek.total!"nsecs";
        writefln("P05_RESULT_V1 %s %s 0 %s %s 0 %s",n,h,setupNs,evaluationNs,serdeNs);
        foreach (row;weights) { foreach (w;row) writef("%.17g ",w); writeln(); }
        foreach (p;restored.vertices) writefln("%.17g %.17g",cast(double)p.x,cast(double)p.y);
        return 0;
    } catch (Throwable error) {
        stderr.writeln(error.msg[0..(error.msg.length<512?error.msg.length:512)]);
        return 2;
    }
}
