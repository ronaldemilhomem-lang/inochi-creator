/*
    Copyright © 2026, InochiVTuber
    Distributed under the 2-Clause BSD License, see LICENSE file.
*/
/**
    InochiVTuber B03/B04: the four workspaces, each with its own panels and layout.

    INC_WORKSPACES describes the same trees as docs/ui/layouts.json, tools/b03_layouts.py compares both.
    What the user moves around in a workspace is kept in layout-<id>.ini, imgui.ini has the current one.
*/
module creator.core.workspace;
import creator.core;
import creator.core.path;
import creator.core.settings;
import creator.panels;
import creator : EditMode, incEditMode, incSetEditMode;
import bindbc.imgui;
import std.algorithm : canFind;
import std.file : exists, readText, write;
import std.path : buildPath;
import std.stdio : stderr;
import std.string : toStringz;

/// A workspace, in the order of the menu and of Ctrl+1 to Ctrl+4
enum Workspace {
    Modeling,
    Rigging,
    Animation,
    Live
}

/// Part of a layout: tabs with panels, or an area which is split in two
struct LayoutNode {
    string[] panels;
    ImGuiDir dir;
    float fraction;

    /// What goes to the side of the split and what stays with the rest
    immutable(LayoutNode)[] children;
}

/// A workspace and its default layout
struct WorkspaceInfo {
    string id;
    EditMode mode;
    LayoutNode layout;
}

private {
    immutable(LayoutNode) tabs(string[] panels...) {
        return immutable(LayoutNode)(panels.idup, ImGuiDir.None, 0);
    }

    immutable(LayoutNode) split(ImGuiDir dir, float fraction, immutable(LayoutNode) side, immutable(LayoutNode) rest) {
        return immutable(LayoutNode)(null, dir, fraction, [side, rest]);
    }

    alias Left = ImGuiDir.Left;
    alias Right = ImGuiDir.Right;
    alias Down = ImGuiDir.Down;
}

/// Indexed by Workspace
static immutable WorkspaceInfo[] INC_WORKSPACES = [
    immutable(WorkspaceInfo)("modelagem", EditMode.ModelEdit,
        split(Left, 0.18, tabs("Nodes"),
        split(Right, 0.24,
            split(Down, 0.45, tabs("Tool Settings", "History"), tabs("Inspector")),
            tabs("Viewport")))),
    immutable(WorkspaceInfo)("rig", EditMode.ModelEdit,
        split(Left, 0.18, tabs("Nodes"),
        split(Right, 0.24,
            split(Down, 0.55, tabs("Parameters"),
            split(Down, 0.35, tabs("Tool Settings", "History"), tabs("Inspector"))),
            tabs("Viewport")))),
    immutable(WorkspaceInfo)("animacao", EditMode.AnimEdit,
        split(Left, 0.18, tabs("Nodes", "Animation List"),
        split(Right, 0.24,
            split(Down, 0.55, tabs("Parameters"), tabs("Inspector", "History")),
            split(Down, 0.25, tabs("Timeline", "Logger"), tabs("Viewport"))))),
    immutable(WorkspaceInfo)("ao_vivo", EditMode.ModelTest,
        split(Right, 0.25,
            split(Down, 0.5, tabs("Scene"), tabs("Tracking")),
            tabs("Viewport"))),
];

private {
    Workspace current;

    // Where to go back to when a project is opened or the animation is left
    Workspace lastEdit;

    bool started;
    bool switchPending;
    Workspace switchTarget;
    bool resetPending;

    // Panels to bring to the front of their tabs once all of them were drawn
    string[] frontPanels;
    int frontPanelsFrames;

    string layoutFile(Workspace workspace) {
        return buildPath(incGetAppConfigPath(), "layout-"~INC_WORKSPACES[workspace].id~".ini");
    }

    bool shownByDefault(ref immutable(LayoutNode) node, string panel) {
        if (node.children.length == 0) return node.panels.canFind(panel);
        return shownByDefault(node.children[0], panel) || shownByDefault(node.children[1], panel);
    }

    /// Reads which panels the user wants to see in the current workspace
    void loadPanels() {
        foreach(panel; incPanels) {
            panel.setWorkspace(INC_WORKSPACES[current].id, shownByDefault(INC_WORKSPACES[current].layout, panel.name));
        }
    }

    void change(Workspace target) {
        size_t length;
        const(char)* layout = igSaveIniSettingsToMemory(&length);
        try {
            write(layoutFile(current), layout[0..length]);
        } catch (Exception ex) {

            // Only the position of the panels is lost
            stderr.writeln("Could not save the layout: ", ex.msg);
        }

        current = target;
        if (INC_WORKSPACES[current].mode == EditMode.ModelEdit) lastEdit = current;
        incSettingsSet("Workspace", INC_WORKSPACES[current].id);
        loadPanels();

        resetPending = true;
        if (!exists(layoutFile(current))) return;
        try {
            string saved = readText(layoutFile(current));
            if (saved.length == 0) return;
            igLoadIniSettingsFromMemory(saved.toStringz, saved.length);
            resetPending = false;
        } catch (Exception ex) {
            stderr.writeln("Could not read the layout: ", ex.msg);
        }
    }

    /// Docks the panels of a layout, returns where the ones which start hidden go
    ImGuiID build(ref immutable(LayoutNode) node, ImGuiID dock) {
        if (node.children.length == 0) {

            // The viewport always takes what's left in the middle
            if (node.panels == ["Viewport"]) return 0;
            foreach(panel; node.panels) igDockBuilderDockWindow(("###"~panel).toStringz, dock);
            if (node.panels.length > 1) frontPanels ~= node.panels[0];
            return dock;
        }

        ImGuiID rest;
        ImGuiID side = igDockBuilderSplitNode(dock, node.dir, node.fraction, null, &rest);
        ImGuiID sideTabs = build(node.children[0], side);
        ImGuiID restTabs = build(node.children[1], rest);
        return node.children[0].panels.canFind("History") || restTabs == 0 ? sideTabs : restTabs;
    }

    void buildLayout(ImGuiID dockspace) {
        igDockBuilderRemoveNodeChildNodes(dockspace);
        frontPanels = null;
        frontPanelsFrames = 10;
        ImGuiID others = build(INC_WORKSPACES[current].layout, dockspace);
        foreach(panel; incPanels) {
            if (panel.alwaysVisible || shownByDefault(INC_WORKSPACES[current].layout, panel.name)) continue;
            igDockBuilderDockWindow(("###"~panel.name).toStringz, others);
        }
        igDockBuilderFinish(dockspace);
    }
}

/**
    Gets the current workspace
*/
Workspace incWorkspace() {
    return current;
}

/**
    Gets whether the workspace can be changed, it can't while a mesh is being edited
*/
bool incWorkspaceCanChange() {
    return incEditMode() != EditMode.VertexEdit;
}

/**
    Changes the workspace when the next frame starts
*/
void incWorkspaceSet(Workspace workspace) {
    if (!incWorkspaceCanChange()) return;
    switchPending = true;
    switchTarget = workspace;
}

/**
    Puts the panels of the current workspace back in place when the next frame starts
*/
void incWorkspaceReset() {
    foreach(panel; incPanels) {
        panel.setVisible(shownByDefault(INC_WORKSPACES[current].layout, panel.name));
    }
    resetPending = true;
}

/**
    Changes the workspace if needed, called before ImGui starts a frame
*/
void incWorkspaceBeforeFrame() {
    if (!started) {
        started = true;
        string id = incSettingsGet("Workspace", "");
        resetPending = true;
        foreach(i, ref info; INC_WORKSPACES) {
            if (info.id != id) continue;
            current = cast(Workspace)i;
            resetPending = false;
        }
        incSettingsSet("Workspace", INC_WORKSPACES[current].id);
        if (INC_WORKSPACES[current].mode == EditMode.ModelEdit) lastEdit = current;
        loadPanels();
    }

    if (!incWorkspaceCanChange()) {
        switchPending = false;
        return;
    }

    if (switchPending) {
        switchPending = false;
        if (switchTarget != current) change(switchTarget);
        if (incEditMode() != INC_WORKSPACES[current].mode) incSetEditMode(INC_WORKSPACES[current].mode);
    } else if (incEditMode() != INC_WORKSPACES[current].mode) {

        // The mode was changed by something else, like opening a project
        switch(incEditMode()) {
            case EditMode.AnimEdit: change(Workspace.Animation); break;
            case EditMode.ModelTest: change(Workspace.Live); break;
            default: change(lastEdit); break;
        }
    }
}

/**
    Builds the default layout if needed, called once the dock space exists
*/
void incWorkspaceBuildLayout(ImGuiID dockspace) {
    if (resetPending) {
        resetPending = false;
        buildLayout(dockspace);
    } else if (frontPanels.length > 0 && !igIsPopupOpen(cast(const(char)*)null, ImGuiPopupFlags.AnyPopup)) {

        // Giving focus would close an open popup, that's why it waits
        if (--frontPanelsFrames > 0) return;
        foreach(panel; frontPanels) igSetWindowFocus(("###"~panel).toStringz);
        igSetWindowFocus("###Viewport");
        frontPanels = null;
    }
}
