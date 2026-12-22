/*
    Copyright © 2026, InochiVTuber contributors
    Distributed under the 2-Clause BSD License, see LICENSE file.

    Authors: InochiVTuber contributors.
*/
module creator.io.safewrite;

import std.file : exists, isFile, remove, rename;
import std.stdio : File, _IONBF;

/**
    Writes the data to `path` and always closes the file, also when the write fails.

    std.file.write (LDC 1.40.0) keeps the handle open on Windows when a write comes up
    short, e.g. on a full disk. The path then stays locked until the editor is closed.
*/
void incWriteFile(string path, const(ubyte)[] data) {
    auto file = File(path, "wb");

    // Unbuffered: a failed write leaves nothing pending that could fail again on close.
    file.setvbuf(0, _IONBF);
    file.rawWrite(data);

    // Errors reported on close (e.g. network drives) are write errors as well.
    file.close();
}

/**
    Replaces `path` only after the data was completely written to `swapPath`.
    If anything fails `path` is left untouched and the partial swap file is removed.
*/
void incWriteFileSwapped(string path, string swapPath, const(ubyte)[] data) {
    scope(failure) {
        try {
            if (swapPath.exists && swapPath.isFile) swapPath.remove;
        } catch (Exception ex) {
            // The original error is the one worth reporting.
        }
    }
    incWriteFile(swapPath, data);
    rename(swapPath, path);
}
