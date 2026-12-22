/*
    Copyright © 2020-2023, Inochi2D Project
    Distributed under the 2-Clause BSD License, see LICENSE file.
    
    Authors: Luna Nielsen
*/
module creator.widgets.mainmenu;
import creator.windows;
import creator.widgets;
import creator.widgets.menuitems;
import creator.actions.nodeclip;
import creator.widgets.parametermenu;
import creator.panels;
import creator.core;
import creator.core.input;
import creator.core.workspace;
import creator.utils.link;
import creator.config;
import creator.io.autosave;
import creator.io.save;
import creator;
import inochi2d;
import inochi2d.core.dbg;

import i18n;
import creator.ext;

import std.string;
import std.stdio;
import std.path;


private {
    bool dbgShowStyleEditor;
    bool dbgShowDebugger;
    bool dbgShowMetrics;
    bool dbgShowStackTool;
}

void incMainMenu() {
    auto io = igGetIO();
    
    // Save these for rendering popups
    auto border = igGetStyle().Colors[ImGuiCol.Border];
    auto borderShadow = igGetStyle().Colors[ImGuiCol.BorderShadow];
    auto seperator = igGetStyle().Colors[ImGuiCol.Separator];

    // Otherwise, hide borders.
    igPushStyleColor(ImGuiCol.Border, ImVec4(0, 0, 0, 0));
    igPushStyleColor(ImGuiCol.BorderShadow, ImVec4(0, 0, 0, 0));
    igPushStyleColor(ImGuiCol.Separator, ImVec4(0, 0, 0, 0));

        menuShortcuts();

        if (!incSettingsGet("hasDoneQuickSetup", false)) igBeginDisabled();

        if(igBeginMainMenuBar()) {
                
            ImVec2 pos;
            igGetCursorPos(&pos);
            igSetCursorPos(ImVec2(pos.x-(igGetStyle().WindowPadding.x/2), pos.y));

            ImVec2 avail;
            igGetContentRegionAvail(&avail);
            version (InBranding) {
                igImage(
                    cast(void*)incGetLogoI2D().getTextureId(), 
                    ImVec2(avail.y*2, avail.y*2), 
                    ImVec2(0, 0), ImVec2(1, 1), 
                    ImVec4(1, 1, 1, 1), 
                    ImVec4(0, 0, 0, 0)
                );
                
                import creator.core.egg : incAdaTickOne;
                if (igIsItemClicked(ImGuiMouseButton.Left)) {
                    incAdaTickOne();
                }
                igSeparator();
            }


            // We do want borders on our popup menus.
            igPushStyleColor(ImGuiCol.Border, border);
            igPushStyleColor(ImGuiCol.BorderShadow, borderShadow);
            igPushStyleColor(ImGuiCol.Separator, seperator);
                if (igBeginMenu(__("File"), true)) {
                    menuFile();
                    igEndMenu();
                }
                if (igBeginMenu(__("Edit"), true)) {
                    menuEdit();
                    igEndMenu();
                }
                if (igBeginMenu(__("View"), true)) {
                    menuView();
                    igEndMenu();
                }
                if (igBeginMenu(__("Model"), true)) {
                    menuModel();
                    igEndMenu();
                }
                if (igBeginMenu(__("Rig"), true)) {
                    menuRig();
                    igEndMenu();
                }
                if (igBeginMenu(__("Physics"), true)) {
                    menuPhysics();
                    igEndMenu();
                }
                if (igBeginMenu(__("Animation"), true)) {
                    menuAnimation();
                    igEndMenu();
                }
                if (igBeginMenu(__("Export"), true)) {
                    menuExport();
                    igEndMenu();
                }
                if (igBeginMenu(__("Help"), true)) {
                    menuHelp();
                    igEndMenu();
                }
            igPopStyleColor();
            igPopStyleColor();
            igPopStyleColor();

            static if (INC_RT_SHOW_DONATION_LINKS) {
                // We need to pre-calculate the size of the right adjusted section
                // This code is very ugly because imgui doesn't really exactly understand this
                // stuff natively.
                float secondSectionLength = 0f;
                secondSectionLength += incMeasureString(_("Donate")).x+16; // Add 16 px padding
                if (incShowStatsForNerds) { // Extra padding I guess
                    secondSectionLength += igGetStyle().ItemSpacing.x;
                    secondSectionLength += incMeasureString("1000ms").x;
                }
                incDummy(ImVec2(-secondSectionLength, 0));
            } else {
                if (incShowStatsForNerds) {
                    float secondSectionLength = igGetStyle().ItemSpacing.x;
                    secondSectionLength += incMeasureString("1000ms").x;
                    incDummy(ImVec2(-secondSectionLength, 0));
                }
            }

            if (incShowStatsForNerds) {
                string fpsText = "%.0fms".format(1000f/io.Framerate);
                float textAreaDummyWidth = incMeasureString("1000ms").x-incMeasureString(fpsText).x;
                incDummy(ImVec2(textAreaDummyWidth, 0));
                incText(fpsText);
            }
            
            static if (INC_RT_SHOW_DONATION_LINKS) {
                // Donate button
                if(igMenuItem(__("Donate"))) {
                    incOpenLink("https://www.patreon.com/clipsey");
                }
            }
            incTooltip(_("Support development via Patreon"));
        }
        igEndMainMenuBar();

        // For quick-setup stuff
        if (!incSettingsGet("hasDoneQuickSetup", false)) igEndDisabled();

    igPopStyleColor();
    igPopStyleColor();
    igPopStyleColor();

    // ImGui Debug Stuff
    if (dbgShowStyleEditor) igShowStyleEditor(igGetStyle());
    if (dbgShowDebugger) igShowAboutWindow(&dbgShowDebugger);
    if (dbgShowStackTool) igShowStackToolWindow();
    if (dbgShowMetrics) igShowMetricsWindow();
}

void incOpenSettings() {
    if (!incIsSettingsOpen) incPushWindow(new SettingsWindow);
}

void incTogglePhysics() {
    incActivePuppet().enableDrivers = !incActivePuppet().enableDrivers;
}

private:

void exportPuppet() {
    const TFD_Filter[] filters = [
        { ["*.inp"], "Inochi2D Puppet (*.inp)" }
    ];

    string file = incShowSaveDialog(filters, "", _("Export..."));
    if (file) incExportINP(file);
}

/// Shortcuts of the menu items. Undo and redo are in incHandleShortcuts, the ones of the
/// animation in incAnimationUpdate and Ctrl+A and Escape in incModelEditorCommonHotKeys.
void menuShortcuts() {
    if (incMenuShortcut!"arquivo.novo") incNewProjectAsk();
    if (incMenuShortcut!"arquivo.abrir") incFileOpen();
    if (incMenuShortcut!"arquivo.salvar") incFileSave(true);
    if (incMenuShortcut!"arquivo.salvar_como") incFileSaveAs();

    // The others must not run while typing, nor behind another window.
    if (igGetIO().WantTextInput || incGetWindowsOpen() > 0) return;
    if (!incSettingsGet("hasDoneQuickSetup", false)) return;

    if (incMenuShortcut!"arquivo.fechar") incCloseProjectAsk();
    if (incMenuShortcut!"arquivo.config") incOpenSettings();
    if (incMenuShortcut!"exp.inp") exportPuppet();
    if (incMenuShortcut!"ajuda.documentacao") incOpenLink("https://github.com/Inochi2D/inochi-creator/wiki");
    if (incMenuShortcut!"ajuda.atalhos") incPushWindow(new ShortcutsWindow);
    if (incMenuShortcut!"fisica.simular") incTogglePhysics();
    if (incMenuShortcut!"fisica.reiniciar") incActivePuppet().resetDrivers();
    if (incMenuShortcut!"ver.espaco_modelagem") incWorkspaceSet(Workspace.Modeling);
    if (incMenuShortcut!"ver.espaco_rig") incWorkspaceSet(Workspace.Rigging);
    if (incMenuShortcut!"ver.espaco_animacao") incWorkspaceSet(Workspace.Animation);
    if (incMenuShortcut!"ver.espaco_ao_vivo") incWorkspaceSet(Workspace.Live);
    if (incEditMode() != EditMode.VertexEdit && incMenuShortcut!"ver.enquadrar") incFocusCamera(incActivePuppet().root);
    if (incEditMode() == EditMode.ModelEdit && incMenuShortcut!"rig.novo_parametro") incParameterAddDefault();

    if (!incCanEditNodes()) return;
    if (incMenuShortcut!"editar.recortar") incCutSelectedNodes();
    if (incMenuShortcut!"editar.copiar") incCopySelectedNodes();
    if (incMenuShortcut!"editar.colar") incPasteNodes();
    if (incMenuShortcut!"editar.duplicar") incDuplicateSelectedNodes();
    if (incMenuShortcut!"editar.excluir") incDeleteSelectedNodes();
}

/// File menu
void menuFile() {
    if (incMenuEntry!"arquivo.novo"()) {
        incNewProjectAsk();
    }
    if (incMenuEntry!"arquivo.abrir"()) {
        incFileOpen();
    }

    string[] prevProjects = incGetPrevProjects();
    AutosaveRecord[] prevAutosaves = incGetPrevAutosaves();
    if (incBeginSubmenu!"arquivo.recentes"(prevProjects.length > 0)) {
        foreach(project; prevProjects) {
            if (igMenuItem(project.baseName.toStringz, "", false, true)) {
                incOpenProject(project);
            }
            incTooltip(project);
        }
        igEndMenu();
    }
    if (incBeginSubmenu!"arquivo.autosalvos"(prevAutosaves.length > 0)) {
        foreach(saveRecord; prevAutosaves) {
            auto autosavePath = saveRecord.autosavePath.baseName.toStringz;
            if (igMenuItem(autosavePath, "", false, true)) {
                incOpenProject(
                    saveRecord.mainsavePath,
                    saveRecord.autosavePath
                );
            }
            incTooltip(saveRecord.autosavePath);
        }
        igEndMenu();
    }
    igSeparator();
    if (incMenuEntry!"arquivo.salvar"()) {
        incFileSave(true);
    }
    if (incMenuEntry!"arquivo.salvar_como"()) {
        incFileSaveAs();
    }
    igSeparator();
    if (igBeginMenu(__("Import"), true)) {
        if (incMenuEntry!"arquivo.importar_psd"()) {
            incPopWelcomeWindow();
            incImportShowPSDDialog();
        }
        incTooltip(_("Import a standard Photoshop PSD file."));
        if (incMenuEntry!"arquivo.importar_kra"()) {
            incPopWelcomeWindow();
            incImportShowKRADialog();
        }
        incTooltip(_("Import a standard Krita KRA file."));
        if (incMenuEntry!"arquivo.importar_inp"()) {
            const TFD_Filter[] filters = [
                { ["*.inp"], "Inochi2D Puppet (*.inp)" }
            ];

            string file = incShowOpenDialog(filters, _("Import..."));
            if (file) {
                incImportINP(file);
            }
        }
        incTooltip(_("Import existing puppet file, editing options limited"));
        if (incMenuEntry!"arquivo.importar_pasta"()) {
            string folder = incShowOpenFolderDialog(_("Select a Folder..."));
            if (folder) {
                incImportFolder(folder);
            }
        }
        incTooltip(_("Supports PNGs, TGAs and JPEGs."));
        igEndMenu();
    }
    if (igBeginMenu(__("Merge"), true)) {
        if (incMenuEntry!"arquivo.mesclar_psd"()) {
            const TFD_Filter[] filters = [
                { ["*.psd"], "Photoshop Document (*.psd)" }
            ];

            string file = incShowOpenDialog(filters, _("Import..."));
            if (file) {
                incPopWelcomeWindow();
                incPushWindow(new PSDMergeWindow(file));
            }
        }
        incTooltip(_("Merge layers from Photoshop document"));
        if (incMenuEntry!"arquivo.mesclar_kra"()) {
            const TFD_Filter[] filters = [
                { ["*.kra"], "Krita Document (*.kra)" }
            ];

            string file = incShowOpenDialog(filters, _("Import..."));
            if (file) {
                incPopWelcomeWindow();
                incPushWindow(new KRAMergeWindow(file));
            }
        }
        incTooltip(_("Merge layers from Krita document"));
        if (incMenuEntry!"arquivo.mesclar_imagens"()) {
            const TFD_Filter[] filters = [
                { ["*.png"], "Portable Network Graphics (*.png)" },
                { ["*.jpeg", "*.jpg"], "JPEG Image (*.jpeg)" },
                { ["*.tga"], "TARGA Graphics (*.tga)" }
            ];

            string path = incShowImportDialog(filters, _("Import..."), true);
            if (path) {
                try {
                    incCreatePartsFromFiles(path.split("|"));
                } catch (Exception ex) {
                    incDialog(__("Error"), ex.msg);
                }
            }
        }
        incTooltip(_("Merges (adds) selected image files to project"));
        igEndMenu();
    }
    igSeparator();
    if (incMenuEntry!"arquivo.fechar"()) {
        incCloseProjectAsk();
    }
    igSeparator();
    if (incMenuEntry!"arquivo.config"()) {
        incOpenSettings();
    }
    // Opens the directory where configuration resides in the user's file browser.
    if (incMenuEntry!"arquivo.pasta_config"()) {
        incOpenLink(incGetAppConfigPath());
    }
    igSeparator();
    if (incMenuEntry!"arquivo.sair"()) {
        incExitSaveAsk();
    }
}

/// Edit menu
void menuEdit() {
    if (incMenuEntry!"editar.desfazer"(incActionCanUndo())) {
        incActionUndo();
    }
    if (incMenuEntry!"editar.refazer"(incActionCanRedo())) {
        incActionRedo();
    }
    igSeparator();
    bool hasSelection = incHasNodeSelection();
    if (incMenuEntry!"editar.recortar"(hasSelection)) {
        incCutSelectedNodes();
    }
    if (incMenuEntry!"editar.copiar"(hasSelection)) {
        incCopySelectedNodes();
    }
    if (incMenuEntry!"editar.colar"(incCanPasteNodes())) {
        incPasteNodes();
    }
    if (incMenuEntry!"editar.duplicar"(hasSelection)) {
        incDuplicateSelectedNodes();
    }
    if (incMenuEntry!"editar.excluir"(hasSelection)) {
        incDeleteSelectedNodes();
    }
    igSeparator();
    if (incMenuEntry!"editar.selecionar_tudo"(incCanEditNodes())) {
        incSelectAll();
    }
    if (incMenuEntry!"editar.limpar_selecao"(hasSelection)) {
        incUnselectNodes();
    }
}

/// View menu
void menuView() {
    if (igBeginMenu(__("Workspace"), incWorkspaceCanChange())) {
        if (incMenuEntry!"ver.espaco_modelagem"(true, incWorkspace() == Workspace.Modeling)) {
            incWorkspaceSet(Workspace.Modeling);
        }
        if (incMenuEntry!"ver.espaco_rig"(true, incWorkspace() == Workspace.Rigging)) {
            incWorkspaceSet(Workspace.Rigging);
        }
        if (incMenuEntry!"ver.espaco_animacao"(true, incWorkspace() == Workspace.Animation)) {
            incWorkspaceSet(Workspace.Animation);
        }
        if (incMenuEntry!"ver.espaco_ao_vivo"(true, incWorkspace() == Workspace.Live)) {
            incWorkspaceSet(Workspace.Live);
        }
        igEndMenu();
    }
    if (incBeginSubmenu!"ver.paineis"()) {
        foreach(panel; incPanels) {

            // Skip panels that'll always be visible
            if (panel.alwaysVisible) continue;

            if (!panel.isActive()) igBeginDisabled();

            // Show menu item for panel
            if(igMenuItem(panel.displayNameC, null, panel.visible, true)) {
                panel.setVisible(!panel.visible);
            }

            if (!panel.isActive()) {
                igEndDisabled();
                incTooltip(_("Panel is not visible in current edit mode."));
            }
        }
        igEndMenu();
    }
    if (incMenuEntry!"ver.resetar_layout"()) {
        incSetDefaultLayout();
    }
    igSeparator();
    if (incMenuEntry!"ver.enquadrar"(incEditMode() != EditMode.VertexEdit)) {
        incFocusCamera(incActivePuppet().root);
    }
    igSeparator();
    if (incMenuEntry!"ver.captura"()) {
        const TFD_Filter[] filters = [
            { ["*.png"], "PNG Image (*.png)" }
        ];

        string filename = incShowSaveDialog(filters, "", _("Save Screenshot..."));
        if (filename) {
            string file = filename.setExtension("png");

            // Dump viewport to RGBA byte array
            int width, height;
            inGetViewport(width, height);
            Texture outTexture = new Texture(null, width, height);

            // Texture data
            inSetClearColor(0, 0, 0, 0);
            inBeginScene();
                incActivePuppet().update();
                incActivePuppet().draw();
            inEndScene();
            ubyte[] textureData = new ubyte[inViewportDataLength()];
            inDumpViewport(textureData);
            inTexUnPremuliply(textureData);
            incResetClearColor();
            
            // Write to texture
            outTexture.setData(textureData);

            outTexture.save(file);
        }
    }
    incTooltip(_("Saves screenshot as PNG of the editor framebuffer."));
    if (incMenuEntry!"ver.estatisticas"(true, incShowStatsForNerds)) {
        incShowStatsForNerds = !incShowStatsForNerds;
        incSettingsSet("NerdStats", incShowStatsForNerds);
    }
    debug {
        igSeparator();
        if (incBeginSubmenu!"ver.depuracao"()) {
            if(igMenuItem(__("Style Editor"), "", dbgShowStyleEditor, true)) dbgShowStyleEditor = !dbgShowStyleEditor;
            if(igMenuItem(__("ImGui Debugger"), "", dbgShowDebugger, true)) dbgShowDebugger = !dbgShowDebugger;
            if(igMenuItem(__("ImGui Metrics"), "", dbgShowMetrics, true)) dbgShowMetrics = !dbgShowMetrics;
            if(igMenuItem(__("ImGui Stack Tool"), "", dbgShowStackTool, true)) dbgShowStackTool = !dbgShowStackTool;
            igEndMenu();
        }
    }
}

/// Model menu
void menuModel() {
    import creator.utils.repair : incAttemptRepairPuppet, incRegenerateNodeIDs, incPremultTextures;

    // The mesh editor drops its history when it closes, these couldn't be undone after that.
    bool canRepair = incEditMode() != EditMode.VertexEdit;

    if (igBeginMenu(__("Textures"), true)) {
        if (incMenuEntry!"modelo.premultiplicar"(canRepair)) {
            incPremultTextures(incActivePuppet());
        }
        incTooltip(_("Premultiplies textures by their alpha component.\n\nOnly use this if your textures look garbled after importing files from an older version of Inochi Creator."));
        if (incMenuEntry!"modelo.sangrar"(canRepair)) {
            incRebleedTextures();
        }
        incTooltip(_("Causes color to bleed out in to fully transparent pixels, this solves outlines on straight alpha compositing.\n\nOnly use this if your game engine can't use premultiplied alpha."));
        if (incMenuEntry!"modelo.mipmaps"()) {
            incRegenerateMipmaps();
        }
        incTooltip(_("Regenerates the puppet's mipmaps."));
        igEndMenu();
    }
    if (incMenuEntry!"modelo.nomes_camadas"()) {
        auto parts = incActivePuppet().getAllParts();
        foreach(ref part; parts) {
            auto expart = cast(ExPart)part;
            if (expart) {
                expart.layerPath = "/"~part.name;
            }
        }
    }
    incTooltip(_("Generates fake layer info based on node names"));
    if (incMenuEntry!"modelo.importar_dados_session"()) {
        const TFD_Filter[] filters = [
            { ["*.inp"], "Inochi2D Puppet (*.inp)" }
        ];

        if (string path = incShowImportDialog(filters, _("Import..."))) {
            Puppet p = inLoadPuppet!ExPuppet(path);
            bool imported = false;

            if ("com.inochi2d.inochi-session.bindings" in p.extData) {
                incActivePuppet().extData["com.inochi2d.inochi-session.bindings"] = p.extData["com.inochi2d.inochi-session.bindings"].dup;
                imported = true;
            }

            if ("com.inochi2d.inochi-session.animations" in p.extData) {
                incActivePuppet().extData["com.inochi2d.inochi-session.animations"] = p.extData["com.inochi2d.inochi-session.animations"].dup;
                imported = true;
            }
            
            if(imported){
                incSetStatus(_("Successfully overwrote Inochi Session tracking data..."));
            } else {
                incDialog(__("Error"), _("There was no Inochi Session data to import!"));
            }

            destroy!false(p);
        }
    }
    incTooltip(_("Imports tracking data from an exported Inochi2D model which has been set up in Inochi Session."));
    igSeparator();
    if (igBeginMenu(__("Puppet Recovery"), true)) {
        if (incMenuEntry!"modelo.reparar"(canRepair)) {
            incAttemptRepairPuppet(incActivePuppet());
        }
        incTooltip(_("Attempts all the recovery and repair methods below on the currently loaded model"));
        if (incMenuEntry!"modelo.regenerar_ids"(canRepair)) {
            incRegenerateNodeIDs(incActivePuppet().root);
        }
        incTooltip(_("Regenerates all the unique IDs for the model"));
        igEndMenu();
    }
}

/// Rig menu
void menuRig() {
    if (incBeginSubmenu!"rig.novo_parametro"(incEditMode() == EditMode.ModelEdit)) {
        incParameterAddMenu(incMenuItemOf!"rig.novo_parametro".shortcut);
        igEndMenu();
    }
    if (incMenuEntry!"rig.zerar_parametros"(incActivePuppet().parameters.length > 0)) {
        foreach(ref parameter; incActivePuppet().parameters) {
            parameter.value = parameter.defaults;
        }
    }
    igSeparator();
    if (incMenuEntry!"rig.pares"()) {
        incPushWindow(new FlipPairWindow());
    }
}

/// Physics menu
void menuPhysics() {
    if (incMenuEntry!"fisica.simular"(true, incActivePuppet().enableDrivers)) {
        incTogglePhysics();
    }
    if (incMenuEntry!"fisica.reiniciar"()) {
        incActivePuppet().resetDrivers();
    }
}

/// Animation menu
void menuAnimation() {
    bool canEdit = incAnimationCanEdit();
    if (incMenuEntry!"animacao.tocar"(canEdit)) {
        incAnimationTogglePlay();
    }
    if (incMenuEntry!"animacao.quadro_anterior"(canEdit)) {
        incAnimationStep(-1);
    }
    if (incMenuEntry!"animacao.proximo_quadro"(canEdit)) {
        incAnimationStep(1);
    }
    igSeparator();
    if (incMenuEntry!"animacao.chave"(canEdit)) {
        incAnimationKeyframeAddAll();
    }
    if (incMenuEntry!"animacao.remover_chave"(canEdit)) {
        incAnimationKeyframeRemoveAll();
    }
    igSeparator();
    if (incMenuEntry!"animacao.nova"(incEditMode() != EditMode.VertexEdit)) {
        incWorkspaceSet(Workspace.Animation);
        incPushWindow(new EditAnimationWindow());
    }
}

/// Export menu
void menuExport() {
    if (incMenuEntry!"exp.inp"()) {
        exportPuppet();
    }
    if (igBeginMenu(__("Image"), true)) {
        if (incMenuEntry!"exp.png"()) {
            const TFD_Filter[] filters = [
                { ["*.png"], "Portable Network Graphics (*.png)" }
            ];

            string file = incShowSaveDialog(filters, "", _("Export..."));
            if (file) incPushWindow(new ImageExportWindow(file.setExtension("png")));
        }
        if (incMenuEntry!"exp.jpeg"()) {
            const TFD_Filter[] filters = [
                { ["*.jpeg", "*.jpg"], "JPEG Image (*.jpeg)" }
            ];

            string file = incShowSaveDialog(filters, "", _("Export..."));
            if (file) incPushWindow(new ImageExportWindow(file.setExtension("jpeg")));
        }
        if (incMenuEntry!"exp.tga"()) {
            const TFD_Filter[] filters = [
                { ["*.tga"], "TARGA Graphics (*.tga)" }
            ];

            string file = incShowSaveDialog(filters, "", _("Export..."));
            if (file) incPushWindow(new ImageExportWindow(file.setExtension("tga")));
        }
        igEndMenu();
    }
    if (incMenuEntry!"exp.video"(incVideoCanExport())) {
        const TFD_Filter[] filters = [
            { ["*.mp4"], "H.264 Video (*.mp4)" },
            { ["*.avi"], "AVI Video (*.avi)" },
            { ["*.webm"], "WebM Video (*.webm)" },
            { ["*.png"], "PNG Sequence (*.png)" }
        ];

        string file = incShowSaveDialog(filters, "", _("Export..."));
        if (file) {

            // Fallback to .mp4
            if (!extension(file)) file = file.setExtension("mp4");
            incPushWindow(new VideoExportWindow(file));
        }
    }
}

/// Help menu
void menuHelp() {
    if (incMenuEntry!"ajuda.documentacao"()) {
        incOpenLink("https://github.com/Inochi2D/inochi-creator/wiki");
    }
    if (incMenuEntry!"ajuda.doc_inochi2d"()) {
        incOpenLink("https://github.com/Inochi2D/inochi2d/wiki");
    }
    if (incMenuEntry!"ajuda.atalhos"()) {
        incPushWindow(new ShortcutsWindow);
    }
    igSeparator();
    static if (INC_BUG_REPORT_URI.length > 0) {
        if (incMenuEntry!"ajuda.bug"()) {
            incOpenLink(INC_BUG_REPORT_URI);
        }
    }
    static if (INC_FEATURE_REQ_URI.length > 0) {
        if (incMenuEntry!"ajuda.ideia"()) {
            incOpenLink(INC_FEATURE_REQ_URI);
        }
    }
    if (incMenuEntry!"ajuda.sobre"()) {
        incPushWindow(new AboutWindow);
    }
}
