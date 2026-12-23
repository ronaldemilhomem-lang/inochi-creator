/*
    Copyright © 2026, InochiVTuber contributors
    Distributed under the 2-Clause BSD License, see LICENSE file.

    Authors: InochiVTuber contributors.
*/
module creator.io.savejob;

import core.thread : Thread;
import creator.io.modeldata;
import creator.io.safewrite;

/**
    Writes a model in the background.

    `build` gives the bytes of the file. It runs in another thread, so it must only use data
    nobody else changes and must not touch OpenGL, ImGui, the settings or the puppet.
*/
class SaveJob {
private:
    Thread thread;
    string error_;
    bool failed_;

    void run(ubyte[] delegate() build, bool keepPrevious) {
        try {
            ubyte[] data = build();
            incCheckModelData(data);
            incWriteFileSwapped(path, path~".swp", data, keepPrevious);
        } catch (Throwable ex) {

            // An error which leaves a thread is lost, and here it would look like a good save.
            failed_ = true;
            error_ = ex.msg;
        }
    }

public:
    /// The file which is replaced once everything is on the disk
    const string path;

    /// Whether this is a backup and not the project itself
    const bool isAutosave;

    /// Called in the main thread after a backup was written
    void delegate() onSaved;

    this(string path, bool isAutosave, ubyte[] delegate() build) {
        this.path = path;
        this.isAutosave = isAutosave;
        this.thread = new Thread(() => run(build, !isAutosave));
        this.thread.start();
    }

    bool isRunning() {
        return thread.isRunning;
    }

    /// Waits until the file was written or the save failed, `failed` is only valid after this
    void wait() {
        thread.join();
    }

    bool failed() {
        return failed_;
    }

    string error() {
        return error_;
    }
}
