/*
    Copyright © 2026, InochiVTuber contributors
    Distributed under the 2-Clause BSD License, see LICENSE file.

    Finds the FFmpeg program without ever looking in the current directory.
    Kept free of graphics and translation so it can be tested by itself.
*/
module creator.io.ffmpegpath;

import std.path : buildPath, dirName, isAbsolute;
import std.process : environment;
import std.string : split, strip;

private {
    version(Windows) enum programName = "ffmpeg.exe";
    else enum programName = "ffmpeg";

    bool canRun(string path) nothrow {
        import std.file : exists, isFile;
        try {
            if (!path.exists || !path.isFile) return false;
        } catch (Exception ex) {
            return false;
        }

        version(Posix) {
            import core.sys.posix.unistd : access, X_OK;
            import std.string : toStringz;
            return access(path.toStringz, X_OK) == 0;
        } else {
            return true;
        }
    }
}

/**
    Finds FFmpeg in appDir (when given) and then in the directories of a PATH variable.

    Starting a program by its bare name makes Windows look in the current directory 
    before PATH, and that is the project's folder when a project is double clicked. 
    Empty and relative PATH entries depend on the current directory too, so they are skipped.

    Returns an absolute path, or null if there is no FFmpeg.
*/
string incFindFFmpeg(string appDir, string pathVariable) {
    version(Windows) enum separator = ";";
    else enum separator = ":";

    string[] directories = appDir.length > 0 ? [appDir] : [];
    foreach (entry; pathVariable.split(separator)) {
        version(Windows) entry = entry.strip.strip("\"");
        directories ~= entry;
    }

    foreach (directory; directories) {
        if (!directory.isAbsolute) continue;

        string candidate = buildPath(directory, programName);
        if (canRun(candidate)) return candidate;
    }
    return null;
}

/**
    Finds the FFmpeg to be used by the editor.

    An ffmpeg.exe next to the editor has always worked on Windows, so it still comes first there.
*/
string incFindFFmpeg() {
    version(Windows) {
        import std.file : thisExePath;
        string appDir = thisExePath().dirName;
    } else {
        string appDir = null;
    }
    return incFindFFmpeg(appDir, environment.get("PATH", ""));
}

unittest {
    import std.array : join;
    import std.conv : octal, text;
    import std.file : chdir, getcwd, mkdirRecurse, rmdirRecurse, setAttributes, tempDir, write;
    import std.process : thisProcessID;

    version(Windows) enum separator = ";";
    else enum separator = ":";

    string root = buildPath(tempDir(), "ivt-ffmpegpath-"~thisProcessID.text);
    string project = buildPath(root, "Projeto da Júlia");
    string installed = buildPath(root, "Program Files", "ffmpeg", "bin");
    string app = buildPath(root, "app");
    string empty = buildPath(root, "empty");

    string previous = getcwd();
    foreach (dir; [project, installed, app, empty]) mkdirRecurse(dir);
    scope(exit) {
        chdir(previous);
        rmdirRecurse(root);
    }

    string place(string dir) {
        string file = buildPath(dir, programName);
        write(file, "x");
        version(Posix) setAttributes(file, octal!755);
        return file;
    }

    // A program planted in the current directory is never picked.
    place(project);
    chdir(project);
    assert(incFindFFmpeg(null, "") is null);
    assert(incFindFFmpeg(empty, empty) is null);
    assert(incFindFFmpeg(null, ["", ".", empty, ""].join(separator)) is null);
    assert(incFindFFmpeg(".", buildPath("..", "Projeto da Júlia")) is null);

    // An installed FFmpeg is still found, even after unsafe entries.
    string real_ = place(installed);
    assert(incFindFFmpeg(null, [".", "", empty, installed].join(separator)) == real_);
    assert(incFindFFmpeg(app, installed) == real_);
    version(Windows) assert(incFindFFmpeg(null, "\""~installed~"\"") == real_);

    // The one next to the editor wins.
    string bundled = place(app);
    assert(incFindFFmpeg(app, installed) == bundled);

    // A folder with the program's name, or a file which can't run, is skipped.
    mkdirRecurse(buildPath(empty, programName));
    assert(incFindFFmpeg(empty, installed) == real_);
    version(Posix) {
        setAttributes(bundled, octal!644);
        assert(incFindFFmpeg(app, installed) == real_);
    }
}
