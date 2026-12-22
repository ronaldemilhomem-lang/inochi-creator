/*
    Copyright © 2026, InochiVTuber
    Distributed under the 2-Clause BSD License, see LICENSE file.
*/
/**
    InochiVTuber B02: list of the keyboard shortcuts, read from the table of the main menu.
*/
module creator.windows.shortcuts;
import creator.windows;
import creator.widgets;
import creator.widgets.menuitems;
import creator.core;
import bindbc.imgui;
import i18n;
import std.string;

private string menuTitle(string id) {
    switch(id[0..id.indexOf('.')]) {
        case "arquivo": return _("File");
        case "editar": return _("Edit");
        case "ver": return _("View");
        case "modelo": return _("Model");
        case "rig": return _("Rig");
        case "fisica": return _("Physics");
        case "animacao": return _("Animation");
        case "exp": return _("Export");
        default: return _("Help");
    }
}

class ShortcutsWindow : Window {
protected:
    override
    void onBeginUpdate() {
        igSetNextWindowSize(ImVec2(460, 520), ImGuiCond.Appearing);
        igSetNextWindowSizeConstraints(ImVec2(360, 240), ImVec2(float.max, float.max));
        super.onBeginUpdate();
    }

    override
    void onUpdate() {
        if (igBeginTable("SHORTCUTS", 2, ImGuiTableFlags.RowBg | ImGuiTableFlags.ScrollY, ImVec2(0, 0), 0)) {
            string lastTitle;
            foreach(item; INC_MENU_ITEMS) {
                if (item.shortcut.length == 0) continue;

                string title = menuTitle(item.id);
                if (title != lastTitle) {
                    igTableNextRow();
                    igTableNextColumn();
                    igTextDisabled("%s", title.toStringz);
                    lastTitle = title;
                }
                igTableNextRow();
                igTableNextColumn();
                incText(_(item.label));
                igTableNextColumn();
                string keys = incShortcutLabel(item.shortcut);
                if (item.alternative.length > 0) keys ~= "  /  "~incShortcutLabel(item.alternative);
                incText(keys);
            }
            igEndTable();
        }
    }

public:
    this() {
        super(_("Keyboard Shortcuts"));
        this.onlyOne = true;
    }
}
