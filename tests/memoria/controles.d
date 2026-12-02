/* SPDX-License-Identifier: BSD-2-Clause
   Q08 intentional defects: child process only; never linked into the editor. */
module controles;
import core.stdc.stdlib : malloc, free;
import core.volatile : volatileLoad, volatileStore;
import std.conv : to;
import std.stdio : writeln;

pragma(inline, false) void leakNative() {
    auto p = cast(ubyte*)malloc(17);
    volatileStore(p, cast(ubyte)42);
}

/// Lê além de um array local: calibra as redzones de pilha do ASan (stack-buffer-overflow).
pragma(inline, false) ubyte stackPeek(size_t offset) {
    ubyte[8] local;
    volatileStore(local.ptr, cast(ubyte)42);
    return volatileLoad(local.ptr + offset);
}

pragma(inline, false) void rethrowException() {
    try { throw new Exception("Q08 controlled rethrow"); }
    catch (Exception error) { throw error; }
}

int main(string[] args) {
    if (args.length < 2) return 2;
    auto mode = args[1];
    size_t offset = args.length > 2 ? args[2].to!size_t : 16;
    if (mode == "exception") {
        try { throw new Exception("Q08 controlled exception"); }
        catch (Exception) { writeln("Q08_EXCEPTION_CAUGHT"); return 0; }
    }
    if (mode == "exception-rethrow") {
        try { rethrowException(); }
        catch (Exception) { writeln("Q08_RETHROW_CAUGHT"); return 0; }
    }
    if (mode == "leak") { leakNative(); return 0; }
    if (mode == "stack-overflow") { writeln(stackPeek(offset)); return 0; }
    if (mode == "gc-boundary") {
        auto data = new ubyte[](8);
        // Deliberately bypass D bounds checks: probes visibility inside a GC allocation.
        writeln(volatileLoad(data.ptr + offset));
        return 0;
    }
    auto p = cast(ubyte*)malloc(8);
    volatileStore(p, cast(ubyte)42);
    if (mode == "uaf") { free(p); writeln(volatileLoad(p)); return 0; }
    if (mode == "overflow") { writeln(volatileLoad(p + offset)); free(p); return 0; }
    if (mode == "clean") { writeln(volatileLoad(p)); free(p); return 0; }
    free(p);
    return 2;
}
