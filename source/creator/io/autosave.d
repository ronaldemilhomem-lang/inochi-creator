/*
    Copyright © 2020-2023, Inochi2D Project
    Distributed under the 2-Clause BSD License, see LICENSE file.
    
    Authors:
        PanzerKern
        Luna Nielsen
*/
module creator.io.autosave;

import creator.windows.autosave;
import creator.core;
import creator.io.safewrite;
import creator;
import creator.widgets.dialog : incDialog;
import i18n;
import inmath : clamp;

import std.algorithm.comparison : max;
import std.format : format;

import std.file;
import std.path;
import std.datetime;
import std.datetime.stopwatch : benchmark, StopWatch;
import std.conv;

private {
    StopWatch autosaveTimer;
    enum InProjectLockfile = "creator-project.lock";
    enum InAutosaveOwnerFile = "project-path.txt";
}

public void startAutosaveTimer() {
    autosaveTimer.start();
}

/**
    The time in minutes between autosaves.
*/
int incGetAutosaveInterval() {
    int interval = incSettingsGet!int("AutosaveInterval", 5);
    return interval;
}

void incSetAutosaveInterval(int interval) {
    // Limit the setting to 24 hours.
    interval = clamp(interval, 1, 1440);
    incSettingsSet("AutosaveInterval", interval);
}

int incGetAutosaveFileLimit() {
    int fileLimit = incSettingsGet!int("AutosaveFileLimit", 3);
    return fileLimit;
}

void incSetAutosaveFileLimit(int fileLimit) {
    // Limit the setting to 1000 files.
    fileLimit = clamp(fileLimit, 1, 1000);
    incSettingsSet("AutosaveFileLimit", fileLimit);
}

bool incGetAutosaveEnabled() {
    bool enabled = incSettingsGet!bool("AutosaveEnabled", true);
    return enabled;
}

void incSetAutosaveEnabled(bool enabled) {
    incSettingsSet("AutosaveEnabled", enabled);
}

struct AutosaveRecord {
    string autosavePath;
    string mainsavePath;
}

AutosaveRecord[] incGetPrevAutosaves() {
    AutosaveRecord[] saveRecords;
    string[] autosavePaths = incSettingsGet!(string[])("prev_autosaves");
    string[] mainsavePaths = incSettingsGet!(string[])("prev_autosave_mainpaths");
    foreach (i, autosavePath; autosavePaths) {
        string mainsavePath = "";
        if (i < mainsavePaths.length) {
            mainsavePath = mainsavePaths[i];
        }
        saveRecords ~= AutosaveRecord(autosavePath, mainsavePath);
    }
    return saveRecords;
}

void incAddPrevAutosave(string autosavePath) {
    import std.algorithm.searching : countUntil;
    import std.algorithm.mutation : remove;
    AutosaveRecord[] saveRecords = incGetPrevAutosaves();

    ptrdiff_t idx = saveRecords.countUntil!"a.autosavePath == b"(autosavePath);
    if (idx >= 0) {
        saveRecords = saveRecords.remove(idx);
    }

    // Put project to the start of the "previous" list and
    // limit to 10 elements
    saveRecords = AutosaveRecord(autosavePath, incProjectPath()) ~ saveRecords;
    if(saveRecords.length > 10) saveRecords.length = 10;

    // Then save.
    string[] autosavePaths;
    string[] mainsavePaths;
    foreach (saveRecord; saveRecords) {
        autosavePaths ~= saveRecord.autosavePath;
        mainsavePaths ~= saveRecord.mainsavePath;
    }
    incSettingsSet("prev_autosaves", autosavePaths);
    incSettingsSet("prev_autosave_mainpaths", mainsavePaths);
    incSettingsSave();
}

/**
    Autosave the project if enough time has passed since last autosave.
*/
void incCheckAutosave() {
    if (incProjectPath.length == 0) {
        // Do nothing, there's nothing to autosave.
        return;
    }

    if (false == incGetAutosaveEnabled()) {
        // User has disabled autosaving.
        return;
    }
    
    long interval = incGetAutosaveInterval();
    long elapsedMinutes = autosaveTimer.peek().total!"minutes";
    if (elapsedMinutes >= interval && !incSaveRunning()) {
        incAutosaveProject(incProjectPath, true);
        autosaveTimer.reset();
    }
}

/**
    Save the project as a rolling backup.
    Doesn't overwrite the main save file.

    Older backups are only removed, and the lockfile only created, once the new backup is
    safely on disk. Returns whether the backup was written, or with `background` whether it started.
*/
bool incAutosaveProject(string path, bool background = false) {
    try {
        string backupDir = getAutosaveDir(path.stripExtension);
        mkdirRecurse(backupDir);
        incWriteAutosaveOwner(backupDir, path);

        // Leave off the .inx extension because it's added by incSaveStart,
        // which also reports its own errors.
        bool started = incSaveStart(buildPath(backupDir, path.stripExtension.baseName), bakStampString(), () {
            incCreateLockfile(path);

            auto entries = currentBackups(backupDir);
            int fileLimit = max(1, incGetAutosaveFileLimit());
            if (entries.length > fileLimit) {
                foreach (entry; entries[0..$-fileLimit]) std.file.remove(entry);
            }

            // Prune autosave list
            incPruneAutosaveList();
        });
        return started && (background || incSaveWait());
    } catch (Exception ex) {
        // A failing backup (full disk, locked file, ...) must never take the editor down.
        incSetStatus(_("Autosave failed: %s").format(ex.msg));
        return false;
    }
}

void incPruneAutosaveList() {
    AutosaveRecord[] saveRecords = incGetPrevAutosaves();
    AutosaveRecord[] newRecords;
    
    import std.algorithm.mutation : remove;

    // Remove save records for invalid indices
    foreach(i; 0..saveRecords.length) {
        if (saveRecords[i].autosavePath.exists()) newRecords ~= saveRecords[i];
    }

    // Then save.
    string[] autosavePaths;
    string[] mainsavePaths;
    foreach (saveRecord; newRecords) {
        autosavePaths ~= saveRecord.autosavePath;
        mainsavePaths ~= saveRecord.mainsavePath;
    }

    incSettingsSet("prev_autosaves", autosavePaths);
    incSettingsSet("prev_autosave_mainpaths", mainsavePaths);
    incSettingsSave();
}

/**
    Create a backup save path string.
*/
string bakStampString() {
    string bakName = Clock.currTime.toUnixTime.text();
    return bakName;
}

/**
    Finds the appropriate directory for storing autosaves that corresponds
    to the given project (path without extension).

    The directory depends on the full path, so that projects which share a
    name but live in different folders never share their backups.
*/
string getAutosaveDir(string projectPath) {
    import std.digest : toHexString, LetterCase;
    import std.digest.sha : sha256Of;

    string fullPath = projectPath.absolutePath.buildNormalizedPath;
    version(Windows) {
        // Paths are case insensitive on Windows
        import std.uni : toLower;
        fullPath = fullPath.toLower;
    }
    string id = sha256Of(fullPath).toHexString!(LetterCase.lower)[0..12].idup;
    return buildPath(incGetAppConfigPath(), "autosaves", projectPath.baseName ~ "-" ~ id);
}

/**
    Notes which project the backups belong to, for people looking through the folder.
*/
private void incWriteAutosaveOwner(string backupDir, string projectPath) {
    string ownerFile = buildPath(backupDir, InAutosaveOwnerFile);
    if (!ownerFile.exists) incWriteFile(ownerFile, cast(const(ubyte)[])projectPath.absolutePath);
}

/**
    Gets the time a backup was made from the stamp in its name, -1 if it has none.
*/
private long backupStamp(string backupPath) {
    import std.string : lastIndexOf;
    string name = backupPath.baseName.stripExtension;
    try {
        return name[name.lastIndexOf('_')+1..$].to!long;
    } catch (ConvException ex) {
        return -1;
    }
}

/**
    Gets the backups in the given directory, from oldest to newest.
*/
string[] currentBackups(string projectAutosaveDir) {
    import std.algorithm : filter, map, sort;
    import std.array : array;
    if (!projectAutosaveDir.exists) return null;

    auto entries = dirEntries(projectAutosaveDir, "*.inx", SpanMode.shallow)
        .filter!(a => a.isFile)
        .map!(a => a.name)
        .filter!(a => backupStamp(a) >= 0)
        .array;
    entries.sort!((a, b) => backupStamp(a) < backupStamp(b));
    return entries;
}

/**
    Opens the newest backup of the project.
    Without any backup it says so and opens the project as it was last saved.
*/
bool incRestoreAutosave(string projectPath) {
    auto entries = currentBackups(getAutosaveDir(projectPath.stripExtension));
    if (entries.length == 0) {
        incDialog(__("Restore Autosave"), _("No backup was found for this project. The last saved version was opened instead."));
        return incOpenProject(projectPath, "");
    }
    return incOpenProject(projectPath, entries[$-1]);
}

/**
    Create the project session's lockfile.
    Does nothing if there already is one for the project.
    This should be called after we have created a backup file which can be
    used to recover from a crash.
*/
void incCreateLockfile(string projectPath) {
    projectPath = projectPath.stripExtension;
    string lockfileDir = getAutosaveDir(projectPath);
    string lockfile = buildPath(lockfileDir, InProjectLockfile);
    mkdirRecurse(lockfileDir);
    write(lockfile, "");
}

/**
    Remove the project session's lockfile, if there is one.
    This should be called during normal app/project close procedure,
    and when manually saving (it will return on next autosave).
*/
void incReleaseLockfile() {
    string projectPath = incProjectPath.stripExtension;
    if (projectPath.length == 0) return;
    string lockfileDir = getAutosaveDir(projectPath);
    string lockfile = buildPath(lockfileDir, InProjectLockfile);
    if (lockfile.exists) {
        lockfile.remove;
    }

    // If the lockfile doesn't exist, it was probably too soon to create anyway.
}

/**
    Check to see if a project session's lockfile exists.
    The presence of this lockfile indicates an autosave may be more recent
    than the main save file.
*/
bool incCheckLockfile(string projectPath) {
    projectPath = projectPath.stripExtension;
    string lockfileDir = getAutosaveDir(projectPath);
    string lockfile = buildPath(lockfileDir, InProjectLockfile);
    return lockfile.exists;
}
