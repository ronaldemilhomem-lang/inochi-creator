/*
    Copyright © 2020-2023, Inochi2D Project
    Distributed under the 2-Clause BSD License, see LICENSE file.
    
    Authors: Luna Nielsen
*/
module creator.io.psd;
import creator;
import std.exception : enforce;
import std.stdio : File;
import creator.ext;
import creator.core.tasks;
import creator.widgets.dialog;
import inochi2d.math;
import inochi2d;
import psd;
import i18n;
import std.format;
import creator.io;
import mir.serde;

private {

}

bool incImportShowPSDDialog() {
    TFD_Filter[] filters = [{ ["*.psd"], "Photoshop Document (*.psd)" }];
    string file = incShowImportDialog(filters, _("Import..."));
    return incAskImportPSD(file);
}

class IncPSDLayer {
    string name;

    bool hidden;
    bool isLayerGroup;
    BlendMode blendMode;

    @serdeIgnore
    Layer psdLayerRef;

    @serdeIgnore
    int index;

    @serdeIgnore
    IncPSDLayer parent;

    IncPSDLayer[] children;

    this(Layer layer, bool isGroup, IncPSDLayer parent = null, int index = 0) {
        this.parent = parent;
        this.psdLayerRef = layer;
        this.name = psdLayerRef.name;
        this.isLayerGroup = isGroup;
        this.index = index;

        switch(layer.blendModeKey) {
            case BlendingMode.Normal: blendMode = BlendMode.Normal; break;
            case BlendingMode.Multiply: blendMode = BlendMode.Multiply; break;
            case BlendingMode.Screen: blendMode = BlendMode.Screen; break;
            case BlendingMode.Overlay: blendMode = BlendMode.Overlay; break;
            case BlendingMode.Darken: blendMode = BlendMode.Darken; break;
            case BlendingMode.Lighten: blendMode = BlendMode.Lighten; break;
            case BlendingMode.ColorDodge: blendMode = BlendMode.ColorDodge; break;
            case BlendingMode.LinearDodge: blendMode = BlendMode.LinearDodge; break;
            case BlendingMode.ColorBurn: blendMode = BlendMode.ColorBurn; break;
            case BlendingMode.HardLight: blendMode = BlendMode.HardLight; break;
            case BlendingMode.SoftLight: blendMode = BlendMode.SoftLight; break;
            case BlendingMode.Difference: blendMode = BlendMode.Difference; break;
            case BlendingMode.Exclusion: blendMode = BlendMode.Exclusion; break;
            case BlendingMode.Subtract: blendMode = BlendMode.Subtract; break;
            default: blendMode = BlendMode.Normal; break;
        }
    }

    /**
        Gets the layer path
    */
    string getLayerPath() {
        return parent !is null ? parent.getLayerPath() ~ "/" ~ name : "/" ~ name;
    }

    /**
        Gets the amount of layers
    */
    int count() {
        int c = 1;
        foreach(child; children) {
            c += child.count;
        }
        return c;
    }
}

IncPSDLayer[] incPSDBuildLayerLayout(PSD document) {
    IncPSDLayer[] outLayers;

    IncPSDLayer[] groupStack;
    int index = 0;
    foreach_reverse(layer; document.layers) {
        index--;
        if (layer.name == "</Layer set>" || layer.name == "</Layer group>") {
            if (groupStack.length == 1) {

                outLayers ~= groupStack[$-1];
                groupStack.length--;
                continue;
            } else if (groupStack.length > 1) {
                groupStack[$-2].children ~= groupStack[$-1];
                groupStack.length--;
                continue;
            }

            // uh, this should not happen?
            throw new Exception("Unexpected closing layer group");
        }

        IncPSDLayer curLayer = new IncPSDLayer(
            layer, 
            !layer.type == LayerType.Any, 
            groupStack.length > 0 ? groupStack[$-1] : null,
            index
        );

        // Add output layers in
        if (curLayer.isLayerGroup) groupStack ~= curLayer;
        else if (groupStack.length > 0) {
            groupStack[$-1].children ~= curLayer;
        } else {
            outLayers ~= curLayer;
        }

    }

    enforce(groupStack.length == 0 && outLayers.length != 0, "PSD sem camadas ou com grupo incompleto.");
    return outLayers;
}

struct IncPSDImportSettings {
    bool keepStructure = false;
}

/**
    Imports a PSD file with user prompt.
    also see incAskImportKRA()
*/
bool incAskImportPSD(string file) {
    if (!file) return false;

    PSDLoadHandler handler = new PSDLoadHandler(file);
    return incKeepStructDialog(handler);
}

class PSDLoadHandler : ImportKeepHandler {
    private string file;

    this(string file) {
        super();
        this.file = file;
    }

    override
    bool load(AskKeepLayerFolder select) {
        switch (select) {
            case AskKeepLayerFolder.NotPreserve:
                return incImportPSD(file, IncPSDImportSettings(false));
            case AskKeepLayerFolder.Preserve:
                return incImportPSD(file, IncPSDImportSettings(true));
            case AskKeepLayerFolder.Cancel:
                return false;
            default:
                throw new Exception("Invalid selection");
        }
    }
}

/**
    Imports a PSD file.
    Note: You should invoke incAskImportPSD for UI interaction.
*/
private class ConfirmPSD : DialogHandler {
    private Puppet pending;
    private string filename;
    private typeof(incActiveProject()) previous;
    private enum tagPSD = "ConfirmPSDReplacement";

    this(Puppet puppet, string file) {
        super(tagPSD);
        pending = puppet;
        filename = file;
        previous = incActiveProject();
    }

    void show() {
        register();
        incDialog(tagPSD, __("File import"),
            _("Substituir o projeto aberto pelo PSD? Alterações não salvas serão perdidas. Cancele para salvar antes."),
            DialogLevel.Warning, DialogButtons.Yes | DialogButtons.Cancel);
    }

    override bool onClickYes() {
        if (pending is null || previous !is incActiveProject()) return false;
        auto puppet = pending;
        pending = null;
        incNewProject();
        incActiveProject().puppet = puppet;
        incFocusCamera(puppet.root);
        incInitAnimationPlayer(puppet);
        incSetStatus(_("%s was imported...".format(filename)));
        return true;
    }

    override bool onClickCancel() {
        pending = null;
        return false;
    }
}

// Read through the same handle used by psd-d. Reject unsupported channels
// before its RGBA extractor indexes the four available color pointers.
private void checkLayers(ref File input, ref PSD doc) {
    enforce(doc.colorMode == ColorMode.RGB && doc.bitsPerChannel == 8 &&
            doc.width > 0 && doc.height > 0 && doc.width <= 30000 && doc.height <= 30000,
            "Esperado PSD RGB de 8 bits.");
    ulong total;
    foreach (ref layer; doc.layers) {
        enforce(!layer.layerMask.length && !layer.vectorMask.length,
            "Este PSD contém máscaras. Importe uma cópia com as máscaras aplicadas à transparência das camadas.");
        if (layer.type != LayerType.Any || layer.name == "</Layer set>" || layer.name == "</Layer group>")
            continue;
        auto w = cast(long)layer.right - layer.left;
        auto h = cast(long)layer.bottom - layer.top;
        enforce(w > 0 && h > 0 && w <= 30000 && h <= 30000, "Dimensões de camada inválidas.");
        total += w * h;
        enforce(total <= 64_000_000, "Camadas excedem o limite de 64 milhões de pixels.");
        uint seen;
        foreach (ch; layer.channels) {
            enforce(ch.type >= -1 && ch.type <= 2, "Canal de máscara ou canal extra incompatível.");
            uint bit = 1u << (ch.type + 1);
            enforce(!(seen & bit), "Canal duplicado.");
            seen |= bit;
            enforce(ch.dataLength >= 2 && cast(ulong)ch.fileOffset + ch.dataLength <= input.size,
                    "Canal truncado.");
            input.seek(ch.fileOffset);
            ubyte[2] code;
            enforce(input.rawRead(code[]).length == 2 && code[0] == 0 && code[1] <= 1,
                    "Compressão incompatível. Use PSD sem compressão ou RLE.");
            if (code[1] == 0)
                enforce(ch.dataLength == 2 + w*h, "Tamanho de canal RAW inválido.");
            else
                checkRLE(input, ch.dataLength - 2, cast(size_t)w, cast(size_t)h);
        }
        enforce(seen == 14 || seen == 15, "Canais RGB incompletos.");
    }
}

private void checkRLE(ref File input, size_t length, size_t width, size_t height) {
    enforce(length >= 2 * height, "Tabela RLE truncada.");
    auto sizes = new ubyte[height * 2];
    enforce(input.rawRead(sizes).length == sizes.length, "Tabela RLE inválida.");
    length -= sizes.length;
    auto buffer = new ubyte[65535];
    foreach (y; 0 .. height) {
        size_t n = (sizes[2*y] << 8) | sizes[2*y+1];
        enforce(n <= length && input.rawRead(buffer[0 .. n]).length == n, "Linha RLE truncada.");
        length -= n;
        size_t pixels;
        for (size_t i = 0; i < n;) {
            auto op = buffer[i++];
            if (op == 128) continue;
            pixels += op < 128 ? op + 1 : 257 - op;
            i += op < 128 ? op + 1 : 1;
            enforce(i <= n && pixels <= width, "Dados RLE inválidos.");
        }
        enforce(pixels == width, "Linha RLE incompleta.");
    }
    enforce(length == 0, "Dados excedentes no canal RLE.");
}

version (InAutomation) private int testDecision;

version (InAutomation) bool incTestPSD(string path, bool keep, bool accept) {
    testDecision = accept ? 1 : -1;
    scope(exit) testDecision = 0;
    return incImportPSD(path, IncPSDImportSettings(keep));
}

bool incImportPSD(string file, IncPSDImportSettings settings = IncPSDImportSettings.init) {
    if (!file.length) return false;
    try {
        import psd : PSD, Layer, LayerType, LayerFlags, parseDocument, BlendingMode;

        auto input = File(file, "rb");
        enforce(input.size >= 38 && input.size <= uint.max, "Tamanho de PSD inválido.");
        PSD doc = parseDocument(input);
        checkLayers(input, doc);
        IncPSDLayer[] layers = incPSDBuildLayerLayout(doc);
        vec2i docCenter = vec2i(doc.width/2, doc.height/2);
        Puppet puppet = new ExPuppet();

        void recurseAdd(Node n, IncPSDLayer layer) {
            
            Node child;
            if (layer.isLayerGroup) {
                if (layer.psdLayerRef.blendModeKey == BlendingMode.PassThrough || layer.psdLayerRef.blendModeKey == BlendingMode.Normal) {
                    if (settings.keepStructure) child = new Node(cast(Node)null);
                } else {
                    child = new Composite(null);
                    (cast(Composite)child).blendingMode = layer.blendMode;
                }
            } else {
                
                layer.psdLayerRef.extractLayerImage();
                inTexPremultiply(layer.psdLayerRef.data);
                auto tex = new Texture(layer.psdLayerRef.data, layer.psdLayerRef.width, layer.psdLayerRef.height);
                ExPart part = incCreateExPart(tex, null, layer.name);
                part.layerPath = layer.getLayerPath();

                auto layerSize = cast(int[2])layer.psdLayerRef.size();
                vec2i layerPosition = vec2i(
                    layer.psdLayerRef.left,
                    layer.psdLayerRef.top
                );

                // TODO: more intelligent placement
                part.localTransform.translation = vec3(
                    (layerPosition.x+(layerSize[0]/2))-docCenter.x,
                    (layerPosition.y+(layerSize[1]/2))-docCenter.y,
                    0
                );


                part.enabled = (layer.psdLayerRef.flags & LayerFlags.Visible) == 0;
                part.opacity = (cast(float)layer.psdLayerRef.opacity)/255;
                part.blendingMode = layer.blendMode;

                child = part;
            }

            if (child) {
                child.name = layer.name;
                child.zSort = -(cast(float)layer.index);
                child.reparent(n, 0);
            }

            // Add children
            foreach(sublayer; layer.children) {
                if (settings.keepStructure) {

                    // Normal adding
                    recurseAdd(child, sublayer);
                } else {

                    if (auto composite = cast(Composite)child) {
                    
                        // Composite child iteration
                        recurseAdd(composite, sublayer);
                    } else {

                        // Non-composite child iteration
                        recurseAdd(n, sublayer);
                    }
                }
            }
        }

        foreach(layer; layers) {
            recurseAdd(puppet.root, layer);
        }

        // Parts are created before their final translations are assigned.
        // Refresh world transforms and geometry before the camera reads bounds.
        puppet.rescanNodes();
        puppet.update();
        puppet.root.getCombinedBounds!true();
        puppet.populateTextureSlots();
        auto confirmation = new ConfirmPSD(puppet, file);
        version (InAutomation) {
            if (testDecision > 0) return confirmation.onClickYes();
            if (testDecision < 0) return confirmation.onClickCancel();
        }
        confirmation.show();
        return true;
    } catch (Exception ex) {
        incSetStatus(_("Import failed..."));
        incDialog(__("Error"), _("Falha ao importar PSD:\n%s").format(ex.msg));
        return false;
    }
}
