/*
    Copyright © 2026, InochiVTuber
    Distributed under the 2-Clause BSD License, see LICENSE file.
*/
/**
    InochiVTuber B02: every item of the main menu, with its label and shortcut.

    The main menu, the shortcuts and the "Keyboard Shortcuts" window all read this table, so what
    the menu shows is what the keyboard does. docs/ui/menus.json describes the same items and
    tools/b02_menus.py compares both.
*/
module creator.widgets.menuitems;
import creator.core.input : incShortcut;
import bindbc.imgui;
import i18n;
import std.string : toStringz;

/// An item of the main menu
struct MenuItem {
    /// Same id as in docs/ui/menus.json
    string id;

    /// Label before translation
    string label;

    /// Shortcut in the format of incShortcut, empty if there is none
    string shortcut;

    /// Other key which does the same, empty if there is none
    string alternative;
}

/// Marks a text for genpot.sh, the translation happens when the item is drawn.
private string N_(string text) { return text; }

/// Items in menu order. The menu is what comes before the "." in the id.
static immutable MenuItem[] INC_MENU_ITEMS = [
    MenuItem("arquivo.novo", N_("New"), "Ctrl+N"),
    MenuItem("arquivo.abrir", N_("Open"), "Ctrl+O"),
    MenuItem("arquivo.recentes", N_("Recent")),
    MenuItem("arquivo.autosalvos", N_("Autosaves")),
    MenuItem("arquivo.salvar", N_("Save"), "Ctrl+S"),
    MenuItem("arquivo.salvar_como", N_("Save As..."), "Ctrl+Shift+S"),
    MenuItem("arquivo.importar_psd", N_("Photoshop Document")),
    MenuItem("arquivo.importar_kra", N_("Krita Document")),
    MenuItem("arquivo.importar_inp", N_("Inochi2D Puppet")),
    MenuItem("arquivo.importar_pasta", N_("Image Folder")),
    MenuItem("arquivo.mesclar_psd", N_("Photoshop Document")),
    MenuItem("arquivo.mesclar_kra", N_("Krita Document")),
    MenuItem("arquivo.mesclar_imagens", N_("Image Files")),
    MenuItem("arquivo.fechar", N_("Close Project"), "Ctrl+W"),
    MenuItem("arquivo.config", N_("Settings"), "Ctrl+,"),
    MenuItem("arquivo.pasta_config", N_("Open Configuration Folder")),
    MenuItem("arquivo.sair", N_("Quit"), "Alt+F4"),

    MenuItem("editar.desfazer", N_("Undo"), "Ctrl+Z"),
    MenuItem("editar.refazer", N_("Redo"), "Ctrl+Shift+Z", "Ctrl+Y"),
    MenuItem("editar.recortar", N_("Cut"), "Ctrl+X"),
    MenuItem("editar.copiar", N_("Copy"), "Ctrl+C"),
    MenuItem("editar.colar", N_("Paste"), "Ctrl+V"),
    MenuItem("editar.duplicar", N_("Duplicate"), "Ctrl+D"),
    MenuItem("editar.excluir", N_("Delete"), "Delete"),
    MenuItem("editar.selecionar_tudo", N_("Select All"), "Ctrl+A"),
    MenuItem("editar.limpar_selecao", N_("Clear Selection"), "Escape"),

    MenuItem("ver.espaco_modelagem", N_("Modeling"), "Ctrl+1"),
    MenuItem("ver.espaco_rig", N_("Rigging"), "Ctrl+2"),
    MenuItem("ver.espaco_animacao", N_("Animation"), "Ctrl+3"),
    MenuItem("ver.espaco_ao_vivo", N_("Live"), "Ctrl+4"),
    MenuItem("ver.paineis", N_("Panels")),
    MenuItem("ver.resetar_layout", N_("Reset Layout")),
    MenuItem("ver.enquadrar", N_("Frame Model"), "F"),
    MenuItem("ver.captura", N_("Save Screenshot")),
    MenuItem("ver.estatisticas", N_("Show Stats for Nerds")),
    MenuItem("ver.depuracao", N_("ImGui Debugging")),

    MenuItem("modelo.importar_dados_session", N_("Import Inochi Session Data")),
    MenuItem("modelo.premultiplicar", N_("Premultiply textures")),
    MenuItem("modelo.sangrar", N_("Bleed textures...")),
    MenuItem("modelo.mipmaps", N_("Generate Mipmaps...")),
    MenuItem("modelo.nomes_camadas", N_("Generate fake layer name info...")),
    MenuItem("modelo.reparar", N_("Attempt full repair...")),
    MenuItem("modelo.regenerar_ids", N_("Regenerate Node IDs")),

    MenuItem("rig.novo_parametro", N_("New Parameter"), "Ctrl+Shift+P"),
    MenuItem("rig.zerar_parametros", N_("Reset parameters")),
    MenuItem("rig.pares", N_("Configure Flip Pairings")),

    MenuItem("fisica.simular", N_("Enable physics"), "Ctrl+Shift+F"),
    MenuItem("fisica.reiniciar", N_("Reset physics"), "Ctrl+Shift+R"),

    MenuItem("animacao.tocar", N_("Play / Pause"), "Space"),
    MenuItem("animacao.quadro_anterior", N_("Previous Frame"), "Left"),
    MenuItem("animacao.proximo_quadro", N_("Next Frame"), "Right"),
    MenuItem("animacao.chave", N_("Add Keyframe"), "K", "N"),
    MenuItem("animacao.remover_chave", N_("Remove Keyframe"), "Shift+K", "R"),
    MenuItem("animacao.nova", N_("New Animation...")),

    MenuItem("exp.inp", N_("Inochi2D Puppet"), "Ctrl+E"),
    MenuItem("exp.png", N_("PNG (*.png)")),
    MenuItem("exp.jpeg", N_("JPEG (*.jpeg)")),
    MenuItem("exp.tga", N_("TARGA (*.tga)")),
    MenuItem("exp.video", N_("Video")),

    MenuItem("ajuda.documentacao", N_("Online Documentation"), "F1"),
    MenuItem("ajuda.doc_inochi2d", N_("Inochi2D Documentation")),
    MenuItem("ajuda.atalhos", N_("Keyboard Shortcuts"), "Ctrl+/"),
    MenuItem("ajuda.bug", N_("Report a Bug")),
    MenuItem("ajuda.ideia", N_("Request a Feature")),
    MenuItem("ajuda.sobre", N_("About")),
];

/// Looks an item up at compile time, a wrong id doesn't build.
template incMenuItemOf(string id) {
    enum MenuItem incMenuItemOf = () {
        foreach(item; INC_MENU_ITEMS) if (item.id == id) return MenuItem(item.id, item.label, item.shortcut, item.alternative);
        assert(0, "Unknown menu item "~id);
    }();
}

/**
    Draws a menu item, returns whether it was clicked
*/
bool incMenuEntry(string id)(bool enabled = true, bool selected = false) {
    enum item = incMenuItemOf!id;
    return igMenuItem(__(item.label), incShortcutLabel(item.shortcut).toStringz, selected, enabled);
}

/**
    Begins a menu item which opens a submenu, igEndMenu is needed when it returns true
*/
bool incBeginSubmenu(string id)(bool enabled = true) {
    enum item = incMenuItemOf!id;
    return igBeginMenu(__(item.label), enabled);
}

/**
    Gets whether the shortcut of a menu item was pressed.
*/
bool incMenuShortcut(string id)(bool repeat = false) {
    enum item = incMenuItemOf!id;
    static assert(item.shortcut.length > 0, id~" has no shortcut");
    static if (item.alternative.length > 0) if (incShortcut(item.alternative, repeat)) return true;
    return incShortcut(item.shortcut, repeat);
}

/**
    Gets the shortcut as it's shown to the user
*/
string incShortcutLabel(string shortcut) {
    switch(shortcut) {
        case "Space": return _("Space");
        case "Left": return _("Left Arrow");
        case "Right": return _("Right Arrow");
        case "Escape": return "Esc";
        default: return shortcut;
    }
}
