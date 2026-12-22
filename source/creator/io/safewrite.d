/*
    Copyright © 2026, InochiVTuber contributors
    Distributed under the 2-Clause BSD License, see LICENSE file.

    Authors: InochiVTuber contributors.
*/
module creator.io.safewrite;

import std.exception : enforce, errnoEnforce;
import std.file : copy, exists, isFile, remove, rename;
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
    syncFile(file);

    // Errors reported on close (e.g. network drives) are write errors as well.
    file.close();
}

/**
    Replaces `path` only after the data was completely written to `swapPath`.
    If anything fails `path` is left untouched and the partial swap file is removed.

    With `keepPrevious` the file which was there before stays as `path`.bak.
*/
void incWriteFileSwapped(string path, string swapPath, const(ubyte)[] data, bool keepPrevious = false) {
    scope(failure) {
        try {
            if (swapPath.exists && swapPath.isFile) swapPath.remove;
        } catch (Exception ex) {
            // The original error is the one worth reporting.
        }
    }
    incWriteFile(swapPath, data);
    enforce(hasContent(swapPath, data), swapPath~": the file on the disk is different from what was written");
    if (keepPrevious) incKeepPrevious(path);
    replaceFile(swapPath, path);
}

private:

/// Waits until the data is on the disk, renaming before that could leave an empty file after a power cut.
void syncFile(ref File file) {
    version(Windows) {
        import core.sys.windows.winbase : FlushFileBuffers;
        import std.windows.syserror : wenforce;
        wenforce(FlushFileBuffers(file.windowsHandle), file.name);
    } else {
        import core.stdc.errno : errno, EINVAL, ENOTSUP;
        import core.sys.posix.unistd : fsync;

        // Some file systems and devices have nothing to sync.
        if (fsync(file.fileno) != 0) errnoEnforce(errno == EINVAL || errno == ENOTSUP, file.name);
    }
}

bool hasContent(string path, const(ubyte)[] data) {
    auto file = File(path, "rb");
    if (file.size != data.length) return false;

    ubyte[] buffer = new ubyte[1 << 20];
    size_t offset;
    while (offset < data.length) {
        ubyte[] chunk = file.rawRead(buffer);
        if (chunk.length == 0 || chunk != data[offset..offset+chunk.length]) return false;
        offset += chunk.length;
    }
    return true;
}

/**
    Keeps the current file as .bak. The current file never leaves its place, and not being able
    to keep it (no space, no permission) is no reason to refuse the save.
*/
void incKeepPrevious(string path) {
    string next = path~".bak.swp";
    try {
        if (!path.exists || !path.isFile) return;
        if (next.exists) next.remove;
        if (!linkFile(path, next)) copy(path, next);
        replaceFile(next, path~".bak");
    } catch (Exception ex) {
        try {
            if (next.exists) next.remove;
        } catch (Exception) { }
    }
}

/// Gives a file a second name, which is faster than a copy. Not all file systems can.
bool linkFile(string path, string other) {
    version(Windows) {
        import core.sys.windows.winbase : CreateHardLinkW;
        import std.utf : toUTF16z;
        return CreateHardLinkW(other.toUTF16z, path.toUTF16z, null) != 0;
    } else {
        import core.sys.posix.unistd : link;
        import std.string : toStringz;
        return link(path.toStringz, other.toStringz) == 0;
    }
}

/// Renames over the destination and waits until the change is on the disk
void replaceFile(string from, string to) {
    version(Windows) {
        import core.sys.windows.winbase : MoveFileExW, MOVEFILE_REPLACE_EXISTING, MOVEFILE_WRITE_THROUGH;
        import std.utf : toUTF16z;
        import std.windows.syserror : wenforce;
        wenforce(MoveFileExW(from.toUTF16z, to.toUTF16z, MOVEFILE_REPLACE_EXISTING | MOVEFILE_WRITE_THROUGH), to);
    } else {
        import core.sys.posix.fcntl : open, O_RDONLY;
        import core.sys.posix.unistd : close, fsync;
        import std.path : dirName;
        import std.string : toStringz;
        rename(from, to);

        // The file is already in place, so a folder which can't be synced is not a failed save.
        int folder = open(to.dirName.toStringz, O_RDONLY);
        if (folder >= 0) {
            fsync(folder);
            close(folder);
        }
    }
}
