/*
    Copyright © 2020-2023, Inochi2D Project
    Distributed under the 2-Clause BSD License, see LICENSE file.
    
    Authors: Luna Nielsen
*/
module creator.panels;
import creator.core;
import creator.core.settings;
import creator.widgets;
import creator : EditMode, incEditMode;
import bindbc.imgui;
import std.string;
import i18n;

/**
    A Widget
*/
abstract class Panel {
private:
    string name_;
    string displayName_;
    bool defaultVisibility;
    const(char)* windowID;
    const(char)* displayNamePtr;

    bool drewContents;
    bool wasVisible;

    // Every workspace remembers its own panels
    string visibleKey;

    void saveVisibility() {
        wasVisible = visible;
        if (visibleKey) incSettingsSet(visibleKey, visible);
    }

protected:
    ImVec2 panelSpace;
    abstract void onUpdate();
    ImGuiWindowFlags flags;
    EditMode activeModes = EditMode.ALL;

    void onBeginUpdate() {

        // Try to begin panel
        flags |= ImGuiWindowFlags.NoCollapse;
        drewContents = incBegin(windowID, &visible, flags);

        // Handle panel visibility settings save for closing tabs
        // and skipping content draw
        if (wasVisible != visible) saveVisibility();
        if (!drewContents) return;

        // Setup debug state and such.
        debug incDebugImGuiState("Panel::onBeginUpdate", 1);
        igGetContentRegionAvail(&panelSpace);
    }
    
    void onEndUpdate() {
        debug if (drewContents) incDebugImGuiState("Panel::onEndUpdate", -1);
        incEnd();

        wasVisible = visible;
    }

    void onInit() { }

public:

    /**
        Whether the panel is visible
    */
    bool visible;

    /**
        Whether the panel is always visible
    */
    bool alwaysVisible = false;

    /**
        Constructs a panel
    */
    this(string name, string displayName, bool defaultVisibility) {
        this.name_ = name;
        this.displayName_ = displayName;
        this.visible = defaultVisibility;
        this.defaultVisibility = defaultVisibility;
    }

    /**
        Initializes the Panel
    */
    final void init_() {
        onInit();

        // Workaround for the fact that panels are initialized in shared static this
        this.displayName_ = _(this.displayName_);

        windowID = "%s###%s".format(displayName_, name_).toStringz;
        displayNamePtr = displayName_.toStringz;
    }

    /**
        Shows or hides the panel in the current workspace
    */
    final void setVisible(bool value) {
        visible = value;
        saveVisibility();
    }

    /**
        Loads the visibility the panel has in a workspace
    */
    final void setWorkspace(string workspace, bool default_) {
        visibleKey = "%s.visible.%s".format(name_, workspace);
        visible = incSettingsGet(visibleKey, default_);
        wasVisible = visible;
    }

    final string name() {
        return name_;
    }

    final string displayName() {
        return displayName_;
    }

    final const(char)* displayNameC() {
        return displayNamePtr;
    }

    final bool isActive() {
        return (incEditMode() & this.activeModes) > 0;
    }

    /**
        Draws the panel
    */
    final void update() {
        this.onBeginUpdate();
            if (drewContents) this.onUpdate();
        this.onEndUpdate();
    }

    final bool getDefaultVisibility() {
        return defaultVisibility;
    }
}

/**
    Auto generate panel adder
*/
template incPanel(T) {
    static this() {
        incAddPanel(new T);
    }
}

/**
    Adds panel to panel list
*/
void incAddPanel(Panel panel) {
    incPanels ~= panel;
}

/**
    Draws panels
*/
void incUpdatePanels() {
    foreach(panel; incPanels) {

        // Don't render panels that aren't visible
        if (!panel.visible && !panel.alwaysVisible) continue;

        // Don't render panels that aren't active
        if (!panel.isActive()) continue;

        panel.update();
    }
}

/**
    Draws panels
*/
void incInitPanels() {
    foreach(panel; incPanels) {
        panel.init_();
    }
}

/**
    Panel list
*/
Panel[] incPanels;