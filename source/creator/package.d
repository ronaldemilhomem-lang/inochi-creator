/*
    Copyright © 2020-2023, Inochi2D Project
    Distributed under the 2-Clause BSD License, see LICENSE file.
    
    Authors: Luna Nielsen
*/
module creator;
import inochi2d;
import inochi2d.core.dbg;
import inochi2d.core.nodes.common;
import creator.viewport;
import creator.viewport.model;
import creator.viewport.model.deform;
import creator.core;
import creator.core.actionstack;
import creator.actions.nodeedit : incDuplicateTexture, incReplaceTextures;
import creator.windows;
import creator.windows.autosave;
import creator.atlas;
import creator.ext;
import creator.io.autosave;
import creator.io.modelcheck;
import creator.io.modelsnapshot;
import creator.io.savejob;
import creator.widgets.dialog;

public import creator.ver;
public import creator.atlas;
public import creator.io;
import creator.core.colorbleed;

import std.path;
import std.format;
import i18n;
import std.algorithm.searching;
import inochi2d.core.animation.player;


/**
    A project
*/
class Project {
    /**
        The puppet in the project
    */
    Puppet puppet;

    /**
        Textures for use in the puppet

        Can be rearranged
    */
    Texture[] textures;
}

private {
    Project activeProject;
    Node[] selectedNodes;
    Drawable[] drawables;
    Parameter armedParam;
    size_t armedParamIdx;
    string currProjectPath;
    SaveJob saveJob;

    void function(Puppet)[] loadCallbacks;
    void function(Puppet)[] saveCallbacks;

    AnimationPlayer incAnimationPlayer;
    AnimationPlaybackRef incAnimationCurrent;
}

void incRegisterLoadFunc(void function(Puppet) func) {
    loadCallbacks ~= func;
}

void incRegisterSaveFunc(void function(Puppet) func) {
    saveCallbacks ~= func;
}

/**
    Edit modes
*/
enum EditMode {
    /**
        Model editing mode
    */
    ModelEdit = 0x1,

    /**
        Vertex Editing Mode
    */
    VertexEdit = 0x2,

    /**
        Animation Editing Mode
    */
    AnimEdit = 0x4,

    /**
        Model testing mode
    */
    ModelTest = 0x8,

    /**
        Not real edit mode, contains all the combined modes
    */
    ALL = ModelEdit | VertexEdit | AnimEdit | ModelTest,
}

bool incShowVertices    = true; /// Show vertices of selected parts
bool incShowBounds      = true; /// Show bounds of selected parts
bool incShowOrientation = true; /// Show orientation gizmo of selected parts

/**
    Current edit mode
*/
EditMode editMode_;

/**
    Clears the imgui data
*/
void incClearImguiData() {
    auto ctx = igGetCurrentContext();
    if (ctx) {
        foreach(ImGuiWindow* window; ctx.Windows.Data[0..ctx.Windows.Size]) {
            if (window) {
                ImGuiStorage_Clear(&window.StateStorage);
            }
        }
    }
}

/**
    Returns the current project path
*/
string incProjectPath() {
    return currProjectPath;
}

/**
    Return a list of prior projects
*/
string[] incGetPrevProjects() {
    return incSettingsGet!(string[])("prev_projects");
}

void incAddPrevProject(string path) {
    import std.algorithm.searching : countUntil;
    import std.algorithm.mutation : remove;
    string[] projects = incGetPrevProjects();

    ptrdiff_t idx = projects.countUntil(path);
    if (idx >= 0) {
        projects = projects.remove(idx);
    }

    // Put project to the start of the "previous" list and
    // limit to 10 elements
    projects = path.dup ~ projects;
    if(projects.length > 10) projects.length = 10;

    // Then save.
    incSettingsSet("prev_projects", projects);
    incSettingsSave();
}

void incInitAnimationPlayer(Puppet puppet) {
    incAnimationPlayer = new AnimationPlayer(activeProject.puppet);
    incAnimationCurrent = null;
}

/**
    Creates a new project
    if you want to call in UI, also see incNewProjectAsk()
*/
void incNewProject() {
    incSaveWait();
    incPopWelcomeWindow();

    // Release lockfile, etc. from prev project
    if (currProjectPath.length > 0) incReleaseLockfile();
    incClearImguiData();

    currProjectPath = "";
    editMode_ = EditMode.ModelEdit;
    import creator.viewport : incViewportReset;
    
    incPopWindowListAll();

    activeProject = new Project;
    activeProject.puppet = new ExPuppet;
    incInitAnimationPlayer(activeProject.puppet);
    incFocusCamera(activeProject.puppet.root);
    incSelectNode(null);
    incDisarmParameter();

    inDbgDrawMeshVertexPoints = true;
    inDbgDrawMeshOutlines = true;
    inDbgDrawMeshOrientation = true;

    incViewportReset();

    incActionClearHistory();
    incFreeMemory();

    incViewportPresentMode(editMode_);
    incSetWindowTitle(_("New Project"));

    startAutosaveTimer();
}

void incResetRootNode(ref Puppet puppet) {
    puppet.root.localTransform.translation = vec3(0, 0, 0);
    puppet.root.localTransform.rotation = vec3(0, 0, 0);
    puppet.root.localTransform.scale = vec2(1, 1);
}

bool incOpenProject(string path) {

    // If the save fails the project stays open, or what was not saved would be lost
    if (!incSaveWait()) return false;

    if (incCheckLockfile(path)) {
        incPushWindow(new RestoreSaveWindow(path));

        //Answering that window is the new trigger for loading the project.
        return false;
    }

    // Usual case
    return incOpenProject(path, "");
}

/**
    mainPath is the canonical project path that the user normally saves to.
    backupPath is the inx file to load all the data from, but is empty string
    when just loading a normal mainsave project file.

    Note: You should not write try-catch blocks when calling this function, as it
        handles FileException internally. Adding try-catch blocks would make debugging more difficult.
*/
bool incOpenProject(string mainPath, string backupPath) {
    import std.path : setExtension, baseName;
    import std.file : FileException;

    if (!incSaveWait()) return false;

    incClearImguiData();
    
    Puppet puppet;
    string[] emptyMeshes;

    // Load the puppet from file
    try {
        if (backupPath.length > 0) {
            puppet = inLoadPuppet!ExPuppet(backupPath);
        } else {
            puppet = inLoadPuppet!ExPuppet(mainPath);
        }
        emptyMeshes = incCheckLoadedPuppet(puppet);
    } catch (FileException ex) {
        // Also handle NFS or I/O errors
        incDialog(__("Error"), ex.msg);
        return false;
    } catch (Exception ex) {
        // for user, we should show a dialog and dump the thrown stack
        import std.file : write;
        import creator.utils.crashdump;
        string report;

        try {
            string path = writeCrashDump("inochi-creator-runtime-error", ex);
            report = _("Please report this file to the developers:\n\n%s").format(path);
        } catch (Exception dumpEx) {
            report = _("Failed to write crash dump file." ~ dumpEx.msg);
        }

        incDialog(__("Error"), ex.msg ~ "\n\n" ~ report);
        return false;
    }

    // Clear out stuff by creating a new project
    incNewProject();

    // Set the path
    currProjectPath = mainPath;
    incAddPrevProject(mainPath);

    incResetRootNode(puppet);

    incActiveProject().puppet = puppet;
    foreach (func; loadCallbacks)
        func(puppet);
    incFocusCamera(incActivePuppet().root);
    incFreeMemory();

    incInitAnimationPlayer(puppet);

    incSetStatus(_("%s opened successfully.").format(currProjectPath));
    incSetWindowTitle(currProjectPath.baseName);
    incWarnEmptyMeshes(emptyMeshes);

    return true;
}

/// Tells which layers had deformations cleared because their mesh is empty.
private void incWarnEmptyMeshes(string[] names) {
    import std.array : join;
    if (names.length == 0) return;
    incDialog(__("Warning!"), _("These layers have an empty mesh, so their deformations were cleared:\n\n%s").format(names.join("\n")));
}

/// Returns true only after the project has been written and committed.
bool incSaveProject(string path, string autosaveStamp = "") {
    if (!incSaveStart(path, autosaveStamp)) return false;
    return incSaveWait();
}

/**
    Starts saving the project as it is right now, the file is written in the background.

    `onSaved` is called in the main thread after a backup was written. Returns false if the save
    couldn't even start. incSaveWait tells whether the file was written.
*/
bool incSaveStart(string path, string autosaveStamp = "", void delegate() onSaved = null) {
    import std.path : setExtension, baseName;

    // One at a time, so that an older save never replaces a newer one
    incSaveWait();

    bool isAutosave = autosaveStamp.length > 0;
    try {
        string finalPath;
        if (isAutosave) {
            finalPath = path ~ "_" ~ autosaveStamp ~ ".inx";
        } else {
            finalPath = path.setExtension(".inx");
        }

        // Remember to populate texture slots otherwise things will break real bad!
        incActivePuppet().populateTextureSlots();
        foreach (func; saveCallbacks)
            func(incActivePuppet());

        auto build = incSnapshotModel(incActivePuppet());
        incActivePuppet().resetDrivers();

        // It doesn't say saved before it is
        if (!isAutosave) incSetStatus(_("Saving %s...").format(finalPath.baseName));
        saveJob = new SaveJob(finalPath, isAutosave, build);
        saveJob.onSaved = onSaved;
        return true;
    } catch(Exception ex) {
        incSaveFailed(path, isAutosave, ex.msg);
        return false;
    }
}

/**
    Waits for the save in progress, if there is one. Has to be called before anything which
    replaces the project or closes the editor. Returns false if that save failed.
*/
bool incSaveWait() {
    import std.path : baseName;
    if (saveJob is null) return true;
    SaveJob job = saveJob;
    saveJob = null;
    job.wait();

    if (job.failed) {
        incSaveFailed(job.path, job.isAutosave, job.error);
        return false;
    }

    try {
        // Failed writes must not change the active path or register a file
        // that does not exist. In particular, closing depends on this result.
        if (job.isAutosave) {
            incAddPrevAutosave(job.path);
            if (job.onSaved !is null) job.onSaved();

            // The project itself was not saved, only a copy
            incSetStatus(_("Backup copy of the project saved."));
            return true;
        }

        currProjectPath = job.path;
        incAddPrevProject(job.path);
        incReleaseLockfile();
        incSetStatus(_("%s saved successfully.").format(currProjectPath));
        incSetWindowTitle(currProjectPath.baseName);
        return true;
    } catch(Exception ex) {
        incSaveFailed(job.path, job.isAutosave, ex.msg);
        return false;
    }
}

/// Gets whether a save is still being written
bool incSaveRunning() {
    return saveJob !is null;
}

/// Finishes the save in progress once its file is written, called every frame
void incSaveUpdate() {
    if (saveJob !is null && !saveJob.isRunning) incSaveWait();
}

void incSaveFailed(string path, bool isAutosave, string error) {

    // Nobody asked for the backup, so it doesn't interrupt the work with a dialog
    if (isAutosave) {
        incSetStatus(_("Autosave failed: %s").format(error));
        return;
    }
    incSetStatus(_("Failed to save %s").format(path));
    incDialog(__("Error"), error);
}

/**
    Imports image files from a selected folder.
*/
void incImportFolder(string folder) {
    incNewProject();

    import std.file : dirEntries, SpanMode;
    import std.path : stripExtension, baseName;

    string[] failedFiles;
    // For each file find PNG, TGA and JPEG files and import them
    Puppet puppet = new ExPuppet();
    size_t i;
    foreach(file; dirEntries(folder, SpanMode.shallow, false)) {
        try {

            // TODO: Check for position.ini

            auto tex = ShallowTexture(file);
            inTexPremultiply(tex.data);

            Part part = inCreateSimplePart(new Texture(tex), null, file.baseName.stripExtension);
            part.zSort = -((cast(float)i++)/100);
            puppet.root.addChild(part);
        } catch(Exception ex) {
            failedFiles ~= ex.msg;
        }
    }

    if (failedFiles.length > 0) {
        import std.array : join;
        incDialog("ImgLoadError", format(_("The following errors occured during file loading\n%s"), failedFiles.join("\n")));
    }
    
    puppet.rescanNodes();
    puppet.populateTextureSlots();
    incActiveProject().puppet = puppet;
    incInitAnimationPlayer(puppet);
    incFocusCamera(incActivePuppet().root);
    incFreeMemory();

    if (failedFiles.length > 0) incSetStatus(_("Folder import completed with errors..."));
    else incSetStatus(_("Folder import completed..."));
    
}

/**
    Imports an Inochi2D puppet
*/
void incImportINP(string file) {
    import std.path : baseName;
    
    incNewProject();
    Puppet puppet;
    string[] emptyMeshes;
    try {

        puppet = inLoadPuppet!ExPuppet(file);
        emptyMeshes = incCheckLoadedPuppet(puppet);
        incSetStatus(_("%s was imported...".format(file)));
        incSetWindowTitle(file.baseName);
    } catch(Exception ex) {
        
        incDialog(__("Error"), ex.msg);
        incSetStatus(_("Import failed..."));
        return;
    }
    incActiveProject().puppet = puppet;
    incAnimationPlayer = new AnimationPlayer(puppet);
    incAnimationCurrent = null;
    incFocusCamera(incActivePuppet().root);
    incFreeMemory();
    incWarnEmptyMeshes(emptyMeshes);
}

/**
    Exports an Inochi2D Puppet
*/
void incExportINP(string file) {
    import creator.windows.inpexport;
    import std.path : setExtension;
    string oFile = file.setExtension(".inp");
    incPushWindow(new ExportWindow(oFile));
}

void incRegenerateMipmaps() {

    // Allow for nice looking filtering
    foreach(texture; incActiveProject().puppet.textureSlots) {
        texture.genMipmap();
        texture.setFiltering(Filtering.Linear);
    }
    incSetStatus(_("Mipmap generation completed."));
}

/**
    Re-bleeds textures in a model
*/
void incRebleedTextures() {
    incTaskAdd("Rebleed", () {
        incTaskStatus("Bleeding textures...");
        Puppet puppet = activeProject.puppet;
        Texture[] textures = puppet.textureSlots.dup;
        Texture[Texture] replacements;
        foreach(i, Texture texture; textures) {
            incTaskProgress(cast(float)i/textures.length);
            incTaskYield();

            // Without an alpha channel there are no transparent pixels to bleed in to.
            if (texture.channels != 4) continue;
            replacements[texture] = incDuplicateTexture(texture);
            incColorBleedPixels(replacements[texture]);
        }

        // The project may have been closed while this was running.
        if (puppet is incActivePuppet()) incReplaceTextures(replacements);
    });
    incSetStatus(_("Texture bleeding completed."));
}

/**
    Force the garbage collector to collect model memory
*/
void incFreeMemory() {
    import core.memory : GC;
    GC.collect();
    GC.minimize();
}

/**
    Gets puppet in active project
*/
ref Puppet incActivePuppet() {
    return activeProject.puppet;
}

/**
    Gets active project
*/
ref Project incActiveProject() {
    return activeProject;
}

/**
    Gets the currently armed parameter
*/
Parameter incArmedParameter() {
    return editMode_ == EditMode.ModelEdit ? armedParam : null;
}

/**
    Gets the currently armed parameter index
*/
size_t incArmedParameterIdx() {
    return editMode_ == EditMode.ModelEdit ? armedParamIdx : 0;
}

/**
    Gets the currently selected node
*/
ref Node[] incSelectedNodes() {
    return selectedNodes;
}

/**
    Gets a list of the current drawables
*/
ref Drawable[] incDrawables() {
    return drawables;
}

/**
    Gets the currently selected root node
*/
ref Node incSelectedNode() {
    return selectedNodes.length == 0 ? incActivePuppet.root : selectedNodes[0];
}

/**
    Arms a parameter
*/
void incArmParameter(size_t i, ref Parameter param) {
    armedParam = param;
    armedParamIdx = i;
    incViewportNodeDeformNotifyParamValueChanged();
    incActivePuppet.enableDrivers = false;
    incActivePuppet.resetDrivers();
}

/**
    Disarms parameter recording
*/
void incDisarmParameter() {
    armedParam = null;
    armedParamIdx = 0;
    incViewportNodeDeformNotifyParamValueChanged();
    incActivePuppet.enableDrivers = true;
    incActivePuppet.resetDrivers();
}

/**
    Selects a node
*/
void incSelectNode(Node n = null) {
    if (n is null) selectedNodes.length = 0;
    else selectedNodes = [n];
    incViewportModelNodeSelectionChanged();
}

/**
    Adds node to selection
*/
void incAddSelectNode(Node n) {
    if (selectedNodes.canFind(n))
        return;
    selectedNodes ~= n;
    incViewportModelNodeSelectionChanged();
}

/**
    Remove node from selection
*/
void incRemoveSelectNode(Node n) {
    foreach(i, nn; selectedNodes) {
        if (n.uuid == nn.uuid) {
            import std.algorithm.mutation : remove;
            selectedNodes = selectedNodes.remove(i);
            incViewportModelNodeSelectionChanged();
        }
    }
}

private void incSelectAllRecurse(Node n) {
    incAddSelectNode(n);
    foreach(child; n.children) {
        incSelectAllRecurse(child);
    }
}

/**
    Selects all nodes
*/
void incSelectAll() {
    if (incArmedParameter()) return;
    incSelectNode();
    foreach(child; incActivePuppet().root.children) {
        incSelectAllRecurse(child);
    }
}

/**
    Unselects nodes
*/
void incUnselectNodes() {
    if (incArmedParameter()) return;
    incSelectNode();
}

/**
    ModelEdit common Hotkeys
    this hotkeys are used in Viewport Panel and Node Panel
*/
void incModelEditorCommonHotKeys() {
    import creator.core.input;
    if (incEditMode != EditMode.ModelEdit)
        return;

    if (!incArmedParameter && (igIsWindowFocused(ImGuiFocusedFlags.ChildWindows) || igIsWindowHovered(ImGuiHoveredFlags.ChildWindows))) {
        if (incShortcut("Ctrl+A"))
            incSelectAll();

        if (igIsKeyDown(ImGuiKey.Escape))
            incUnselectNodes();
    }
}

/**
    Gets whether the node is in the selection
*/
bool incNodeInSelection(Node n) {
    foreach(i, nn; selectedNodes) {
        if (nn is null) continue;
        
        if (n.uuid == nn.uuid) return true;
    }

    return false;
}

/**
    Focus camera at node
*/
void incFocusCamera(Node node) {
    import creator.viewport : incViewportTargetZoom, incViewportTargetPosition;
    if (node is null) return;

    // Calculate actual center.
    vec4 bounds = node.getCombinedBounds();
    if (auto drawable = cast(Drawable)node) {
        drawable.updateBounds();
        bounds = drawable.bounds;
    }
    vec2 pos = bounds.xy+((bounds.zw - bounds.xy)*0.5);

    // Focus camera to calculated center
    incFocusCamera(node, vec2(-pos.x, -pos.y));
}

/**
    Focus camera at node
*/
void incFocusCamera(Node node, vec2 position) {
    import creator.viewport : incViewportTargetZoom, incViewportTargetPosition;
    if (node is null) return;

    int width, height;
    inGetViewport(width, height);

    auto nt = node.transform;

    vec4 bounds = node.getCombinedBounds();
    vec2 boundsSize = bounds.zw - bounds.xy;
    if (auto drawable = cast(Drawable)node) {
        boundsSize = drawable.bounds.zw - drawable.bounds.xy;
    } else {
        nt.translation = vec3(bounds.x + ((bounds.z-bounds.x)*0.5), bounds.y + ((bounds.w-bounds.y)*0.5), 0);
    }
    

    float largestViewport = min(width, height);
    float largestBounds = max(boundsSize.x, boundsSize.y);

    float factor = largestViewport/largestBounds;
    incViewportTargetZoom = clamp(factor*0.90, 0.1, 2.5);

    incViewportTargetPosition = vec2(
        position.x,
        position.y
    );
}

/**
    Gets the current editing mode
*/
EditMode incEditMode() {
    return editMode_;
}

/**
    Sets the current editing mode
*/
void incSetEditMode(EditMode editMode, bool unselect = true) {
    incViewportWithdrawMode(editMode_);

    if (armedParam) {
        armedParam.value = armedParam.getClosestKeypointValue(armedParam.value);
    }
    if (unselect) incSelectNode(null);
    if (editMode != EditMode.ModelEdit) {
        drawables = activeProject.puppet.findNodesType!Drawable(activeProject.puppet.root);
    }
    editMode_ = editMode;

    incViewportPresentMode(editMode_);
    incAnimationPlayer.stopAll(true);
    incAnimationPlayer.destroyAll();
    incAnimationCurrent = null;
}

/**
    Sets the current animation being edited
*/
void incAnimationChange(string name) {
    incAnimationPlayer.stopAll(true);
    incAnimationCurrent = incAnimationPlayer.createOrGet(name);
    
    import creator.panels.timeline : incAnimationTimelineUpdate;
    incAnimationTimelineUpdate(*incAnimationCurrent.animation);
}

/**
    Gets a list of editable animations
*/
string[] incAnimationKeysGet() {
    return incActivePuppet().getAnimations().keys;
}

/**
    Gets the current animation being edited
*/
ref AnimationPlayer incAnimationPlayerGet() {
    return incAnimationPlayer;
}

/**
    Gets the current animation being edited
*/
AnimationPlaybackRef incAnimationGet() {
    return incAnimationCurrent;
}

void incAnimationRender() {
    incAnimationPlayer.update(deltaTime());
    if (incAnimationCurrent) incAnimationCurrent.render();
}

/**
    Updates the current animation being edited
*/
void incAnimationUpdate() {

    if (incAnimationCurrent && (incAnimationCurrent.isRunning() || incAnimationCurrent.isPlayingLeadOut()) && !incAnimationCurrent.paused) {
        incAnimationRender();
    }

    if (incEditMode() == EditMode.AnimEdit && incAnimationCurrent && incGetWindowsOpen() == 0) {
        bool shift = igGetIO().KeyShift;
        if (igIsKeyPressed(ImGuiKey.Space, false)) incAnimationTogglePlay();
        if (igIsKeyPressed(ImGuiKey.LeftArrow, true)) incAnimationStep(-1);
        if (igIsKeyPressed(ImGuiKey.RightArrow, true)) incAnimationStep(1);

        // K and Shift+K are the shortcuts in the menu, the others were already there.
        if (!igGetIO().WantTextInput) {
            if ((igIsKeyPressed(ImGuiKey.K, false) && !shift) || igIsKeyPressed(ImGuiKey.N, false) || igIsKeyPressed(ImGuiKey.Insert, false))
                incAnimationKeyframeAddAll();
            if ((igIsKeyPressed(ImGuiKey.K, false) && shift) || igIsKeyPressed(ImGuiKey.R, false) || igIsKeyPressed(ImGuiKey.Delete, false))
                incAnimationKeyframeRemoveAll();
        }
    }
}

/**
    Gets whether there's an animation open for editing
*/
bool incAnimationCanEdit() {
    return incEditMode() == EditMode.AnimEdit && incAnimationCurrent;
}

/**
    Plays or pauses the current animation, with Ctrl it goes back to the start
*/
void incAnimationTogglePlay() {
    if (!incAnimationCanEdit()) return;
    if (!incAnimationCurrent.playing || incAnimationCurrent.paused){
        if (igIsKeyDown(ImGuiKey.LeftCtrl) || igIsKeyDown(ImGuiKey.RightCtrl) && incAnimationCurrent.frame != 0) {
            incAnimationCurrent.seek(0);
        }
        
        incAnimationCurrent.play(true);
    } else {
        if (igIsKeyDown(ImGuiKey.LeftCtrl) || igIsKeyDown(ImGuiKey.RightCtrl)) {
            incAnimationPlayer.stopAll(igIsKeyDown(ImGuiKey.LeftShift) || igIsKeyDown(ImGuiKey.RightShift));
        } else {
            incAnimationCurrent.pause();
        }
    }
}

/**
    Moves the current animation by some frames, it stops at the ends
*/
void incAnimationStep(int frames) {
    if (!incAnimationCanEdit()) return;
    int target = cast(int)incAnimationCurrent.frame+frames;
    if (target < 0 || target >= cast(int)incAnimationCurrent.frames) return;
    incAnimationCurrent.seek(target);
    incAnimationRender();
}

/**
    Adds a keyframe with the current value to every lane
*/
void incAnimationKeyframeAddAll() {
    if (!incAnimationCanEdit()) return;
    foreach(ref lane; incAnimationCurrent.animation.lanes) {
        auto param = lane.paramRef.targetParam;
        auto axis = lane.paramRef.targetAxis;
        auto value = param.value.vector[axis];

        incAnimationKeyframeAdd(param, axis, value);
    }
}

/**
    Removes the keyframe of the current frame from every lane
*/
void incAnimationKeyframeRemoveAll() {
    if (!incAnimationCanEdit()) return;
    foreach(ref lane; incAnimationCurrent.animation.lanes) {
        incAnimationKeyframeRemove(lane.paramRef.targetParam, lane.paramRef.targetAxis);
    }
}

/**
    Adds a keyframe to the current animation
*/
void incAnimationKeyframeAdd(ref Parameter param, int axis, float value) {
    foreach(ref lane; incAnimationCurrent.animation.lanes) {
        if (lane.paramRef.targetParam == param && axis == lane.paramRef.targetAxis) {

            // Try editing current frame
            foreach(ref frame; lane.frames) {
                if (frame.frame == incAnimationCurrent.frame) {
                    frame.value = value;
                    return;
                }
            }

            // Try adding a new keyframe
            lane.frames ~= Keyframe(
                incAnimationCurrent.frame,
                value,
                0.5
            );
            lane.updateFrames();
            return;
        }
    }

    incAnimationCurrent.animation.lanes ~= AnimationLane(
        param.uuid,
        new AnimationParameterRef(param, axis),
        [
            Keyframe(
                incAnimationCurrent.frame,
                value,
                0.5
            ),
        ],
        InterpolateMode.Linear
    );
    
    import creator.panels.timeline : incAnimationTimelineUpdate;
    incAnimationTimelineUpdate(*incAnimationCurrent.animation);
}

/**
    Removes a keyframe to the current animation
*/
bool incAnimationKeyframeRemove(ref Parameter param, int axis) {
    import std.algorithm.mutation : remove;
    foreach(ref lane; incAnimationCurrent.animation.lanes) {
        if (lane.paramRef.targetParam == param && axis == lane.paramRef.targetAxis) {

            // Try editing current frame
            foreach(i; 0..lane.frames.length) {
                if (lane.frames[i].frame == incAnimationCurrent.frame) {
                    lane.frames = lane.frames.remove(i);
                    return true;
                }
            }
        }
    }

    return false;
}
