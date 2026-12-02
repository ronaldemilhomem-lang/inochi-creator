/* SPDX-License-Identifier: BSD-2-Clause
   Q08 toolchain regression: never linked into the editor. */
module eh_catch_probe;

import core.volatile : volatileLoad, volatileStore;
import std.stdio : writeln;

__gshared ubyte* escaped;

pragma(inline, false) void caughtAndThrown(Exception original, size_t offset) {
    ubyte[8] local;
    try { throw original; }
    catch (Exception caught) {
        // A real stack error in the same function must still be detected.
        volatileStore(local.ptr + offset, cast(ubyte)42);
        if (caught !is original)
            throw new Exception("Q08 catch changed exception identity");
        throw caught;
    }
}

pragma(inline, false) void escapeLocal() {
    ubyte[32] local;
    volatileStore(local.ptr, cast(ubyte)42);
    escaped = local.ptr;
}

int main(string[] args) {
    if (args.length != 2) return 2;
    if (args[1] == "uar") {
        escapeLocal();
        writeln(volatileLoad(escaped)); // intentional stack-use-after-return
        return 0;
    }
    if (args[1] != "rethrow" && args[1] != "overflow") return 2;
    auto original = new Exception("Q08 preserved exception");
    foreach (_; 0 .. 100) {
        Exception observed;
        try { caughtAndThrown(original, args[1] == "overflow" ? 16 : 0); }
        catch (Exception caught) { observed = caught; }
        // Do not use assert: the campaign compiles with -release.
        if (observed !is original || observed.msg != "Q08 preserved exception") return 3;
    }
    writeln("Q08_EH_IDENTITY_OK");
    return 0;
}
