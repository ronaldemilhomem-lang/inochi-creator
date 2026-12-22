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
    float behindZ = 0;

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

private bool endsGroup(ref Layer layer) {
    return layer.type == LayerType.SectionDivider ||
        layer.name == "</Layer set>" || layer.name == "</Layer group>";
}

IncPSDLayer[] incPSDBuildLayerLayout(PSD document) {
    IncPSDLayer[] outLayers;

    IncPSDLayer[] groupStack;
    int index = 0;
    foreach_reverse(layer; document.layers) {
        index--;
        if (endsGroup(layer)) {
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
            layer.type != LayerType.Any,
            groupStack.length > 0 ? groupStack[$-1] : null,
            index
        );

        // Add output layers in
        if (curLayer.isLayerGroup) {
            enforce(groupStack.length < 64, "Grupos PSD excedem 64 níveis.");
            groupStack ~= curLayer;
        }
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
    private bool applied;
    private bool live;
    private bool finalFade;
    private typeof(incActiveProject()) previous;
    private enum tagPSD = "ConfirmPSDReplacement";

    this(Puppet puppet, string file, bool applied, bool live, bool finalFade) {
        super(tagPSD);
        pending = puppet;
        this.applied = applied;
        this.live = live;
        this.finalFade = finalFade;
        filename = file;
        previous = incActiveProject();
    }

    void show() {
        register();
        incDialog(tagPSD, __("File import"),
            (live ? _("A opacidade dos grupos compatíveis acompanha o movimento. Máscaras aninhadas combinadas se movem juntas com o subgrupo. Mantenha a peça Máscara PSD na frente das demais peças do grupo.\n\n") : "") ~
            (finalFade ? _("A máscara final atua sobre tudo que já foi desenhado. Mantenha os subgrupos alinhados e evite adicionar outras camadas atrás da pasta principal.\n\n") : "") ~
            (applied ? _("Recortes e demais máscaras ficam nas texturas, na posição importada. Guarde o PSD original.\n\n") : "") ~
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

// psd-d 0.6.3 drops the mask flags. Inspect the original records first so
// relative, disabled, inverted and parameterized masks cannot look ordinary.
private bool[] maskRecords(ref File input) {
    ulong end = input.size;
    void need(ulong n) {
        auto pos = input.tell();
        enforce(pos <= end && n <= end-pos, "Registro de camada PSD truncado.");
    }
    void skip(ulong n) {
        need(n);
        input.seek(input.tell() + n);
    }
    uint number(size_t n) {
        need(n);
        ubyte[4] buf;
        enforce(input.rawRead(buf[0 .. n]).length == n, "PSD truncado.");
        uint value;
        foreach (b; buf[0 .. n]) value = (value << 8) | b;
        return value;
    }
    enforce(number(4) == 0x38425053 && number(2) == 1, "Esperado PSD versão 1.");
    skip(20);
    skip(number(4)); // Color mode
    skip(number(4)); // Resources
    auto outer = number(4);
    need(outer);
    end = input.tell() + outer;
    auto info = number(4);
    need(info);
    end = input.tell() + info;
    int count = cast(short)number(2);
    if (count < 0) count = -count;
    enforce(count > 0 && count <= 4096, "Número de camadas fora do limite.");
    auto masked = new bool[count];
    foreach (ref hasMask; masked) {
        skip(16);
        auto channels = number(2);
        enforce(channels <= 56, "Quantidade de canais inválida.");
        skip(channels * 6 + 12); // descriptors, blend, opacity, clipping, flags, filler
        auto extra = number(4);
        need(extra);
        enforce(extra >= 4, "Registro de máscara incompleto.");
        auto next = input.tell() + extra;
        auto size = number(4);
        if (size) {
            enforce(size == 20 && extra >= 24, "Apenas máscaras raster simples são suportadas.");
            skip(16);
            auto background = number(1);
            enforce((background == 0 || background == 255) && number(1) == 0 && number(2) == 0,
                    "Opções de máscara incompatíveis. O projeto foi mantido.");
            hasMask = true;
        }
        input.seek(next);
    }
    input.seek(0);
    return masked;
}

private class RasterMask {
    LayerMask rect;
    ubyte[] coverage;
    bool group;
    bool spatial;
    bool distributeClip;
    bool finalFade;
    bool clipPieces;
    bool pieceStencil;
    bool pieceOpacity;
    ExPart stencilSource;
    ubyte stencilLevel;
    ubyte opacity = 255;

    // Front-to-back alpha of unattenuated children. Allocate only tiles
    // touched by fractional coverage, including outside a white mask.
    ushort[][ulong] tiles;
    size_t allocated;

    ubyte attenuate(int x, int y, ubyte alpha, ubyte partOpacity, ubyte coverage,
                    bool contributes, ref size_t activePixels) {
        if (coverage == 0 || opacity == 0) return 0;
        if (coverage == 255 && opacity == 255) return alpha;
        double m = (cast(double)coverage * opacity) / 65025.0;
        if (!contributes || partOpacity == 0) return cast(ubyte)(alpha * m + 0.5);
        ulong key = (cast(ulong)(cast(uint)x >> 5) << 32) | (cast(uint)y >> 5);
        auto slot = key in tiles;
        if (slot is null) {
            enforce(activePixels + 1024 <= 64_000_000, "Composição de grupos excede o limite de memória.");
            tiles[key] = new ushort[1024];
            allocated += 1024;
            activePixels += 1024;
            slot = key in tiles;
        }
        auto front = &(*slot)[(y & 31) * 32 + (x & 31)];
        double f = *front / 65535.0;
        double a = (cast(double)alpha * partOpacity) / 65025.0;
        *front = cast(ushort)((f + (1.0 - f) * a) * 65535.0 + 0.5);
        // For foreground alpha f, the new part must contribute m*(1-f)*a
        // after the already emitted foreground of alpha m*f.
        return cast(ubyte)(alpha * m * (1.0 - f) / (1.0 - m * f) + 0.5);
    }
}

private RasterMask readMask(ref File input, ref Layer layer, bool group) {
    if (!layer.layerMask.length) {
        if (!group || layer.opacity == 255) return null;
        auto uniform = new RasterMask;
        uniform.group = true;
        uniform.opacity = layer.opacity;
        uniform.rect.defaultColor = 255;
        return uniform;
    }
    auto mask = layer.layerMask[0];
    auto mw = cast(size_t)(mask.right - mask.left);
    auto mh = cast(size_t)(mask.bottom - mask.top);
    auto coverage = new ubyte[mw * mh + 1];
    // The mask has its own rectangle, independent of the RGB planes.
    ChannelInfo[] colors;
    foreach (ch; layer.channels) {
        if (ch.type != -2) {
            colors ~= ch;
            continue;
        }
        readPlane(input, ch, mw, mh, coverage);
    }
    layer.channels = colors;
    auto result = new RasterMask;
    result.rect = mask;
    result.coverage = coverage[0 .. mw * mh];
    result.group = group;
    if (group) result.opacity = layer.opacity;
    return result;
}

private void applyMask(ref Layer layer, RasterMask plane, bool contributes, ref size_t activePixels) {
    auto mask = plane.rect;
    auto mw = cast(size_t)(mask.right - mask.left);
    auto mh = cast(size_t)(mask.bottom - mask.top);
    auto width = cast(size_t)layer.width;
    foreach (y; 0 .. cast(size_t)layer.height) {
        auto my = cast(long)layer.top - mask.top + cast(long)y;
        foreach (x; 0 .. width) {
            auto mx = cast(long)layer.left - mask.left + cast(long)x;
            auto alpha = (y * width + x) * 4 + 3;
            ubyte value = mask.defaultColor;
            if (!layer.data[alpha]) continue;
            if (mx >= 0 && my >= 0 && mx < mw && my < mh) {
                auto index = cast(size_t)my * mw + cast(size_t)mx;
                value = plane.coverage[index];
            }
            if (plane.group) {
                layer.data[alpha] = plane.attenuate(layer.left + cast(int)x, layer.top + cast(int)y,
                    layer.data[alpha], layer.opacity, value, contributes, activePixels);
            } else {
                layer.data[alpha] = cast(ubyte)(layer.data[alpha] * value / 255);
            }
        }
    }
}

// A binary clip commutes with source-over at each source pixel. A partial
// fade does not: two opaque overlapping pieces at 50% would produce 75%.
// Qualify the whole family before changing any child. A black exterior
// bounds each result by the parent rectangle, even for white child masks.
private bool canDistributeClip(IncPSDLayer layer, RasterMask plane) {
    if (layer.children.length < 2 || !plane.coverage.length ||
        plane.rect.defaultColor != 0) return false;
    auto m = plane.rect;
    ulong padded = (cast(ulong)(m.right - m.left) + 2) * (m.bottom - m.top + 2);
    if (padded > 64_000_000 / layer.children.length) return false;
    foreach (child; layer.children) {
        if (!child.isLayerGroup || !child.psdLayerRef.layerMask.length ||
            !child.children.length) return false;
        if (!sharedSurface(child)) return false;
    }
    bool fractional = plane.opacity != 255;
    foreach (value; plane.coverage) {
        if (value != 0 && value != 255) {
            fractional = true;
            break;
        }
    }
    if (!fractional) return true;

    // A fractional parent can be applied separately only where at most
    // one child contributes. Use the stationary mask bounds, never the
    // initial piece positions. White outside can contribute anywhere.
    foreach (i, child; layer.children) {
        auto a = child.psdLayerRef.layerMask[0];
        if (a.defaultColor != 0) return false;
        foreach (previous; layer.children[0 .. i]) {
            auto b = previous.psdLayerRef.layerMask[0];
            if (a.left < b.right && b.left < a.right &&
                a.top < b.bottom && b.top < a.bottom) return false;
        }
    }
    return true;
}

private ubyte coverageAt(RasterMask plane, int x, int y) {
    auto rect = plane.rect;
    if (x < rect.left || x >= rect.right || y < rect.top || y >= rect.bottom)
        return rect.defaultColor;
    return plane.coverage[(y - rect.top) * (rect.right - rect.left) + (x - rect.left)];
}

// Read on the parent grid without modifying the probed mask. If a later
// sibling conflicts, the fallback still needs the original PSD coordinates.
// Reuse one plane, never allocate the union of distant rectangles.
private ubyte[] coverageOnRoot(RasterMask plane, RasterMask root, ref ubyte[] scratch) {
    import std.algorithm.comparison : min, max;
    auto a = plane.rect;
    auto b = root.rect;
    if (a.left == b.left && a.top == b.top && a.right == b.right && a.bottom == b.bottom)
        return plane.coverage;
    if (scratch.length != root.coverage.length)
        scratch = new ubyte[root.coverage.length];
    scratch[] = a.defaultColor;
    int left = max(a.left, b.left), right = min(a.right, b.right);
    int top = max(a.top, b.top), bottom = min(a.bottom, b.bottom);
    if (left < right && top < bottom) {
        size_t count = right - left;
        foreach (y; top .. bottom) {
            size_t src = (y-a.top)*(a.right-a.left) + (left-a.left);
            size_t dst = (y-b.top)*(b.right-b.left) + (left-b.left);
            scratch[dst .. dst+count] = plane.coverage[src .. src+count];
        }
    }
    return scratch;
}

private void alignToRoot(RasterMask plane, RasterMask root) {
    ubyte[] scratch;
    plane.coverage = coverageOnRoot(plane, root, scratch);
    // The final fade has no geometry outside this black-exterior root.
    plane.rect = root.rect;
}

private float pairedOpacity(IncPSDLayer layer, RasterMask outer, RasterMask inner) {
    if (layer.parent is null || (layer.parent.children.length != 1 && !outer.distributeClip) ||
        !layer.parent.psdLayerRef.layerMask.length || !layer.children.length ||
        !outer.coverage.length || !inner.coverage.length) return -1;
    if (!sharedSurface(layer)) return -1;
    auto a = outer.rect;
    auto b = inner.rect;
    import std.algorithm.comparison : min, max;
    auto field = b;
    // A black exterior clips the product. With two white exteriors,
    // either rectangle can change the result, including disjoint islands.
    if (!a.defaultColor && !b.defaultColor) {
        field.left = max(a.left, b.left);
        field.top = max(a.top, b.top);
        field.right = min(a.right, b.right);
        field.bottom = min(a.bottom, b.bottom);
        if (field.left >= field.right || field.top >= field.bottom) {
            // Keep both pieces editable even when their intersection is empty.
            outer.spatial = inner.spatial = true;
            inner.coverage = null;
            return 0;
        }
    } else if (a.defaultColor && b.defaultColor) {
        field.left = min(a.left, b.left);
        field.top = min(a.top, b.top);
        field.right = max(a.right, b.right);
        field.bottom = max(a.bottom, b.bottom);
    } else if (!a.defaultColor) {
        field = a;
    }
    long width = cast(long)field.right - field.left;
    long height = cast(long)field.bottom - field.top;
    // Very distant white masks can span much more than both inputs.
    // Fall back to the static path before allocating or changing either plane.
    if (width > 30000 || height > 30000 || (width+2)*(height+2) > 64_000_000)
        return -1;
    // Reuse the inner buffer when its coordinates and stride are unchanged.
    bool reuse = field.left == b.left && field.top == b.top &&
                 field.right == b.right && field.bottom == b.bottom;
    auto product = reuse ? inner.coverage : new ubyte[cast(size_t)(width * height)];
    size_t index;
    foreach (y; field.top .. field.bottom) {
        foreach (x; field.left .. field.right) {
            auto value = coverageAt(outer, x, y) * coverageAt(inner, x, y);
            product[index++] = cast(ubyte)((value + 127) / 255);
        }
    }
    inner.rect = field;
    inner.coverage = product;
    inner.rect.defaultColor = cast(ubyte)(a.defaultColor & b.defaultColor);
    outer.spatial = true;
    inner.spatial = true;
    return (cast(float)outer.opacity * inner.opacity) / 65025.0f;
}

// Opacity commutes with a single raster piece, even when it moves.
// With multiple pieces their overlap must be composited first.
private bool singleRaster(IncPSDLayer group) {
    return group.children.length == 1 && !group.children[0].isLayerGroup;
}

// The foreground composite stays live. Background folders use their
// own front-to-back alpha compensation before DestinationOver drawing.
private bool normalBackground(IncPSDLayer layer) {
    if (!layer.isLayerGroup) return layer.blendMode == BlendMode.Normal;
    foreach (child; layer.children)
        if (!normalBackground(child)) return false;
    return true;
}

private void orderBackground(IncPSDLayer parent) {
    // Keep folder nodes and their children close in absolute Z so
    // reparenting does not lose precision. PSD records are capped at 4096.
    float fadeZ = -cast(float)parent.children[0].index;
    float spacing = 1.0f / (parent.count + 1);
    size_t rank = 0;
    void visit(IncPSDLayer layer) {
        layer.behindZ = fadeZ - cast(float)(++rank) * spacing;
        foreach (child; layer.children) visit(child);
    }
    foreach (back; parent.children[1 .. $]) visit(back);
}

// The isolated surface is initially clear. Draw the folder, fade it,
// then insert normal rasters from nearest to farthest behind it.
private bool canDrawBehind(IncPSDLayer layer) {
    if (layer.children.length < 2 || !layer.psdLayerRef.layerMask.length ||
        layer.psdLayerRef.layerMask[0].defaultColor) return false;
    auto front = layer.children[0];
    if (!front.isLayerGroup || front.psdLayerRef.layerMask.length ||
        front.psdLayerRef.opacity == 255 || singleRaster(front)) return false;
    foreach (back; layer.children[1 .. $])
        if (!normalBackground(back)) return false;
    return true;
}

// Composite scans through ordinary nodes and sorts descendant pieces by
// their document order. An unmasked folder containing every piece can
// use this surface's opacity. Once a branch splits, that would fade siblings.
private bool sharedSurface(IncPSDLayer layer, bool whole = true, bool direct = true) {
    if (direct && canDrawBehind(layer))
        return sharedSurface(layer.children[0], false, false);
    whole = whole && layer.children.length == 1;
    foreach (child; layer.children) {
        if (!child.isLayerGroup) continue;
        // A bottom folder can fade before its foreground siblings. Only
        // a bounded mask guarantees the pass covers every visible pixel.
        bool bottom = direct && layer.children[$-1] is child &&
            layer.psdLayerRef.layerMask.length && !layer.psdLayerRef.layerMask[0].defaultColor;
        if (child.psdLayerRef.layerMask.length ||
            (child.psdLayerRef.opacity != 255 && !whole && !bottom &&
             !singleRaster(child)) ||
            !sharedSurface(child, whole, false)) return false;
    }
    return true;
}

private float liveOpacity(IncPSDLayer layer, RasterMask plane) {
    if (layer.children.length == 0 || !sharedSurface(layer)) return -1;
    if (!plane.coverage.length) {
        float opacity = plane.opacity / 255.0f;
        plane.spatial = true;
        plane.opacity = 255;
        return opacity;
    }
    // Even a constant rectangle is spatial if its exterior differs.
    // Baking it into each piece would move the cutout with the artwork.
    plane.spatial = true;
    ubyte level = plane.coverage[0];
    foreach (v; plane.coverage)
        if (v != level) return plane.opacity / 255.0f;
    if (!plane.rect.defaultColor && level > 0 && level < 255) {
        // Keep the existing editable group opacity and clip at the boundary.
        plane.coverage[] = 255;
        return (cast(float)level * plane.opacity) / 65025.0f;
    }
    return plane.opacity / 255.0f;
}

// Draw last inside the composite. DestinationIn multiplies premultiplied
// color and alpha together. Its stencil clips pixels beyond a black field.
// For white outside, erase by the inverse coverage only inside the rectangle.
private void attachCoverage(Node surface, RasterMask plane, vec2i center, string path, ExPart target = null) {
    auto m = plane.rect;
    int w = m.right - m.left;
    int h = m.bottom - m.top;
    bool white = m.defaultColor == 255;
    // The sampler blends with transparent black outside a texture. Pad the
    // field by one replicated texel so that an already filtered silhouette
    // does not receive a second fade. Keep the mesh at the PSD rectangle.
    import std.algorithm.comparison : clamp;
    // A constant folder fade needs one texel plus its filtering margin,
    // while the mesh still spans the full parent mask.
    bool uniformFade = plane.finalFade && !plane.coverage.length;
    int tw = uniformFade ? 3 : w + 2, th = uniformFade ? 3 : h + 2;
    enforce(cast(ulong)tw * th <= 64_000_000, "Máscara excede o limite com margem.");
    auto rgba = new ubyte[cast(size_t)tw * th * 4];
    foreach (y; 0 .. th) {
        auto row = clamp(y-1, 0, h-1) * w;
        foreach (x; 0 .. tw) {
            ubyte v = uniformFade ? plane.opacity : plane.coverage[row + clamp(x-1, 0, w-1)];
            rgba[(y*tw+x)*4+3] = white ? cast(ubyte)(255-v) : v;
        }
    }
    auto tex = new Texture(rgba, tw, th);
    float u = 1.0f/tw, v0 = 1.0f/th;
    float left = -(w/2), top = -(h/2);
    MeshData mesh = MeshData([
        vec2(left, top), vec2(left, top+h),
        vec2(left+w, top), vec2(left+w, top+h)
    ], [
        vec2(u, v0), vec2(u, 1-v0), vec2(1-u, v0), vec2(1-u, 1-v0)
    ], [0, 1, 2, 2, 1, 3]);
    auto field = new ExPart(mesh, [tex], null);
    field.name = "Máscara PSD";
    field.layerPath = path ~ "/Máscara PSD";
    field.blendingMode = white ? BlendMode.SliceFromLower : BlendMode.DestinationIn;
    field.localTransform.translation = vec3(
        (m.left + w/2) - center.x, (m.top + h/2) - center.y, 0);
    // A scene-level fade occupies the folder's own PSD slot. Its children
    // draw first (larger Z), then the fade, then any foreground siblings.
    // Reparenting preserves this absolute Z. Local masks stay last inside
    // their composite, where they cannot affect other folders.
    field.zSort = plane.finalFade ? surface.zSortNoOffset : -1;
    field.reparent(surface, 0);
    if (target !is null) {
        // Hidden in the color pass. The mask pass draws this stationary
        // sibling explicitly, even while the artwork moves or is hidden.
        field.enabled = false;
        plane.stencilSource = field;
        field.maskAlphaThreshold = 0.5f;
        target.masks ~= MaskBinding(field.uuid, MaskingMode.Mask, field);
    } else if (!white && !plane.finalFade) {
        field.maskAlphaThreshold = 0;
        (cast(Composite)surface).masks ~= MaskBinding(field.uuid, MaskingMode.Mask, field);
    }
}

// Read through the same handle used by psd-d. Reject unsupported channels
// before its RGBA extractor indexes the four available color pointers.
private bool checkLayers(ref File input, ref PSD doc, bool[] masks) {
    import std.algorithm.searching : canFind;
    enforce(doc.colorMode == ColorMode.RGB && doc.bitsPerChannel == 8 &&
            doc.width > 0 && doc.height > 0 && doc.width <= 30000 && doc.height <= 30000,
            "Esperado PSD RGB de 8 bits.");
    enforce(doc.layers.length == masks.length, "Lista de camadas divergente.");
    bool applied = masks.canFind(true);
    foreach (ref entry; doc.layers)
        if ((entry.type == LayerType.OpenFolder || entry.type == LayerType.ClosedFolder) &&
            entry.opacity != 255) applied = true;
    ulong total;
    foreach (index, ref layer; doc.layers) {
        enforce(!layer.vectorMask.length && layer.layerMask.length == (masks[index] ? 1 : 0),
                "Máscara vetorial ou registro de máscara incompatível.");
        bool group = layer.type != LayerType.Any || endsGroup(layer);
        if (endsGroup(layer)) {
            enforce(!masks[index], "Divisor de grupo com máscara inválida.");
            continue;
        }
        // psd-d stores the negation of the clipping byte (true means base).
        if (applied) {
            enforce(layer.clipping && (layer.blendModeKey == BlendingMode.Normal ||
                    (group && layer.blendModeKey == BlendingMode.PassThrough)),
                    "Use mistura Normal e camadas sem recorte para aplicar máscaras.");
        }
        if (masks[index]) {
            auto m = layer.layerMask[0];
            long mw = cast(long)m.right - m.left;
            long mh = cast(long)m.bottom - m.top;
            enforce(mw > 0 && mh > 0 && mw <= 30000 && mh <= 30000, "Dimensões de máscara inválidas.");
            total += mw * mh;
        }
        if (group) {
            enforce(total <= 64_000_000, "Máscaras excedem o limite de pixels.");
            bool found;
            foreach (ch; layer.channels) {
                if (ch.type != -2) {
                    enforce(ch.type >= -1 && ch.type <= 2, "Canal de grupo incompatível.");
                    continue;
                }
                enforce(!found && ch.dataLength >= 2 &&
                        cast(ulong)ch.fileOffset + ch.dataLength <= input.size,
                        "Máscara de grupo duplicada ou truncada.");
                found = true;
            }
            enforce(found == masks[index], "Canal de máscara de grupo inconsistente.");
            continue;
        }
        auto w = cast(long)layer.right - layer.left;
        auto h = cast(long)layer.bottom - layer.top;
        enforce(w > 0 && h > 0 && w <= 30000 && h <= 30000, "Dimensões de camada inválidas.");
        total += w * h;
        enforce(total <= 64_000_000, "Camadas excedem o limite de 64 milhões de pixels.");
        bool maskChannel;
        uint seen;
        foreach (ch; layer.channels) {
            enforce(ch.dataLength >= 2 && cast(ulong)ch.fileOffset + ch.dataLength <= input.size,
                    "Canal truncado.");
            if (ch.type == -2) {
                enforce(!maskChannel && masks[index], "Canal de máscara inesperado.");
                maskChannel = true;
                continue;
            }
            enforce(ch.type >= -1 && ch.type <= 2, "Canal de máscara ou canal extra incompatível.");
            uint bit = 1u << (ch.type + 1);
            enforce(!(seen & bit), "Canal duplicado.");
            seen |= bit;
        }
        enforce(maskChannel == masks[index], "Canal de máscara ausente.");
        enforce(seen == 14 || seen == 15, "Canais RGB incompletos.");
    }
    return applied;
}

// Decode only the declared payload. One spare output byte distinguishes an
// exact fit (possibly with a split zlib trailer) from oversized output.
private void readPlane(ref File input, ChannelInfo ch, size_t width, size_t height, ubyte[] buffer) {
    import etc.c.zlib : z_stream, inflateInit, inflate, inflateEnd, Z_OK, Z_NO_FLUSH, Z_STREAM_END;

    input.seek(ch.fileOffset);
    ubyte[2] code;
    enforce(input.rawRead(code[]).length == 2 && code[0] == 0 && code[1] <= 3,
            "Compressão de canal PSD incompatível.");
    size_t remaining = ch.dataLength - 2;
    const pixels = width * height;
    enforce(buffer.length == pixels + 1, "Tamanho inválido do plano PSD.");
    if (code[1] == 0) {
        enforce(remaining == pixels && input.rawRead(buffer[0 .. pixels]).length == pixels,
                "Tamanho de canal RAW inválido.");
        return;
    }
    if (code[1] == 1) {
        checkRLE(input, remaining, width, height, buffer[0 .. pixels]);
        return;
    }

    z_stream stream;
    enforce(inflateInit(&stream) == Z_OK, "Falha ao iniciar descompressão ZIP.");
    scope(exit) inflateEnd(&stream);
    stream.next_out = buffer.ptr;
    stream.avail_out = cast(uint)buffer.length;
    ubyte[16384] chunk = void;
    while (true) {
        if (!stream.avail_in && remaining) {
            size_t n = remaining < chunk.length ? remaining : chunk.length;
            enforce(input.rawRead(chunk[0 .. n]).length == n, "Canal ZIP truncado.");
            remaining -= n;
            stream.next_in = chunk.ptr;
            stream.avail_in = cast(uint)n;
        }
        const status = inflate(&stream, Z_NO_FLUSH);
        enforce(stream.avail_out > 0, "Canal ZIP excede as dimensões declaradas.");
        if (status == Z_STREAM_END) break;
        enforce(status == Z_OK, "Canal ZIP inválido ou truncado.");
    }
    enforce(!remaining && !stream.avail_in && stream.avail_out == 1,
            "Tamanho ou fim de canal ZIP inválido.");
    if (code[1] == 3) {
        // PSD 8-bit prediction is modulo 256 and restarts at every scanline.
        foreach (y; 0 .. height) {
            auto row = buffer[y * width .. (y + 1) * width];
            foreach (x; 1 .. width) row[x] = cast(ubyte)(row[x] + row[x - 1]);
        }
    }
}

private void readPixels(ref File input, ref Layer layer) {
    const w = cast(size_t)layer.width;
    const h = cast(size_t)layer.height;
    auto plane = new ubyte[w * h + 1];
    auto rgba = new ubyte[w * h * 4];
    // checkLayers requires RGB and readMask has separated channel -2.
    if (layer.channels.length == 3)
        for (size_t i = 3; i < rgba.length; i += 4) rgba[i] = 255;
    foreach (ch; layer.channels) {
        readPlane(input, ch, w, h, plane);
        size_t slot = ch.type == -1 ? 3 : ch.type;
        for (size_t i = slot, p = 0; i < rgba.length; i += 4, ++p) rgba[i] = plane[p];
    }
    layer.data = rgba;
}

private void checkRLE(ref File input, size_t length, size_t width, size_t height, ubyte[] decoded = null) {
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
            size_t count = op < 128 ? op + 1 : 257 - op;
            size_t bytes = op < 128 ? count : 1;
            enforce(i + bytes <= n && pixels + count <= width, "Dados RLE inválidos.");
            if (decoded.length) {
                auto start = y * width + pixels;
                if (op < 128) decoded[start .. start + count] = buffer[i .. i + count];
                else decoded[start .. start + count] = buffer[i];
            }
            i += bytes;
            pixels += count;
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
        auto masks = maskRecords(input);
        PSD doc = parseDocument(input);
        checkLayers(input, doc, masks);
        bool baked, dynamicGroups, finalFade;
        IncPSDLayer[] layers = incPSDBuildLayerLayout(doc);
        vec2i docCenter = vec2i(doc.width/2, doc.height/2);
        Puppet puppet = new ExPuppet();

        RasterMask[] parents;
        ulong visits;
        size_t activePixels;
        // Reading channel -2 consumes it. Cache each probed child even if
        // a later sibling disqualifies this family for the live path.
        RasterMask[IncPSDLayer] probed;
        RasterMask probe(IncPSDLayer sub) {
            if (auto cached = sub in probed) return *cached;
            auto result = readMask(input, sub.psdLayerRef, true);
            probed[sub] = result;
            return result;
        }

        // Coincident bounds do not imply coincident coverage. Only distribute
        // a partial parent where at most one child can contribute. Check
        // entire bilinear footprints, including diagonal neighbors.
        bool canShareGradient(IncPSDLayer group, RasterMask outer) {
            auto rect = outer.rect;
            if (group.children.length < 2 || !outer.coverage.length || rect.defaultColor)
                return false;
            int w = rect.right - rect.left, h = rect.bottom - rect.top;
            if (cast(ulong)(w+2)*(h+2) > 64_000_000 / group.children.length) return false;
            bool needsAlignment;
            foreach (sub; group.children) {
                if (!sub.isLayerGroup || !sub.children.length || !sub.psdLayerRef.layerMask.length)
                    return false;
                if (!sharedSurface(sub)) return false;
                auto m = sub.psdLayerRef.layerMask[0];
                // White exteriors may overlap anywhere inside the parent.
                if (m.defaultColor || m.left != rect.left || m.right != rect.right ||
                    m.top != rect.top || m.bottom != rect.bottom) needsAlignment = true;
            }
            // Layout is front-to-back. DestinationIn is safe only at the
            // bottom of the scene, even if a background is initially hidden.
            bool bottommost = layers[$-1] is group;
            if (needsAlignment && bottommost) {
                outer.finalFade = true;
                return false;
            }
            // With an external background, test actual overlap on the root
            // grid. Never apply DestinationIn to the whole scene.
            ubyte[] scratch;
            auto occupied = new bool[outer.coverage.length];
            auto parent = outer.coverage;
            foreach (sub; group.children) {
                auto pixels = coverageOnRoot(probe(sub), outer, scratch);
                foreach (y; 0 .. h) {
                    int dy = y+1 < h ? w : 0;
                    foreach (x; 0 .. w) {
                        int i = y*w+x, j = x+1 < w ? i+1 : i;
                        // Overlap is invisible only when the entire filtered
                        // footprint is transparent. A single nonzero neighbor
                        // can still mix both subgroups at the boundary.
                        if (!(parent[i] | parent[j] | parent[i+dy] | parent[j+dy])) continue;
                        if (outer.opacity == 255 && parent[i] == 255 && parent[j] == 255 &&
                            parent[i+dy] == 255 && parent[j+dy] == 255) continue;
                        if (!(pixels[i] | pixels[j] | pixels[i+dy] | pixels[j+dy])) continue;
                        if (occupied[i]) {
                            outer.finalFade = bottommost;
                            return false;
                        }
                        occupied[i] = true;
                    }
                }
            }
            return true;
        }

        // An opacity-only folder has no rectangle. At the bottom of the
        // scene the union of black-exterior child masks bounds every pose.
        // Do not mutate the parent until all children and budgets qualify.
        bool prepareUniformFade(IncPSDLayer group, RasterMask outer) {
            import std.algorithm.comparison : min, max;
            if (outer.coverage.length || group.children.length < 2 ||
                layers[$-1] !is group) return false;
            auto bounds = outer.rect;
            foreach (i, sub; group.children) {
                if (!sub.isLayerGroup || !sub.children.length || !sub.psdLayerRef.layerMask.length)
                    return false;
                if (!sharedSurface(sub)) return false;
                auto m = sub.psdLayerRef.layerMask[0];
                if (m.defaultColor) return false;
                if (!i) bounds = m;
                else {
                    bounds.left = min(bounds.left, m.left);
                    bounds.top = min(bounds.top, m.top);
                    bounds.right = max(bounds.right, m.right);
                    bounds.bottom = max(bounds.bottom, m.bottom);
                }
            }
            long width = cast(long)bounds.right - bounds.left;
            long height = cast(long)bounds.bottom - bounds.top;
            if (width > 30000 || height > 30000 ||
                (width+2)*(height+2) > 64_000_000 / (group.children.length+1)) return false;
            outer.rect = bounds;
            outer.coverage = new ubyte[cast(size_t)(width*height)];
            outer.coverage[] = 255;
            outer.finalFade = true;
            return true;
        }

        bool canClipPieces(IncPSDLayer group, RasterMask outer) {
            // Composite opacity also works without a parent raster mask.
            if (group.children.length < 2) return false;
            ubyte[] scratch;
            foreach (sub; group.children) {
                if (!sub.isLayerGroup || !sub.children.length || !sub.psdLayerRef.layerMask.length ||
                    (sub.psdLayerRef.flags & LayerFlags.Visible) != 0) return false;
                // The stencil is attached to a direct piece sibling. Do not
                // anchor it inside a nested folder that can move separately.
                foreach (piece; sub.children)
                    if (piece.isLayerGroup) return false;
                auto mask = probe(sub);
                if (!mask.coverage.length) return false;
                auto pixels = mask.coverage;
                if (mask.rect.defaultColor) {
                    // A black parent bounds a white-exterior stencil. Keep
                    // the existing bottom-folder fade and bound all copies.
                    auto r = outer.rect;
                    if (r.defaultColor || layers[$-1] is group ||
                        (cast(ulong)(r.right-r.left)+2)*(r.bottom-r.top+2) >
                            64_000_000 / group.children.length) return false;
                    // Probe without mutating a mask needed by the fallback.
                    pixels = coverageOnRoot(mask, outer, scratch);
                }
                // Stencil represents the shape, opacity represents the one
                // nonzero level. A fractional level must not be distributed
                // over multiple pieces that can overlap after animation.
                foreach (v; pixels) {
                    if (v == 0) continue;
                    if (mask.stencilLevel && v != mask.stencilLevel) return false;
                    mask.stencilLevel = v;
                }
                if (sub.children.length > 1 &&
                    (mask.opacity != 255 || mask.stencilLevel != 255)) return false;
            }
            return true;
        }

        void recurseAdd(Node n, IncPSDLayer layer, bool visible = true) {
            auto cached = layer in probed;
            auto plane = cached is null ? readMask(input, layer.psdLayerRef, layer.isLayerGroup) : *cached;
            if (cached !is null) probed.remove(layer);
            float live = -1;
            if (layer.isLayerGroup && settings.keepStructure && plane !is null) {
                if (layer.behindZ > 0) {
                    // Never use a scene-wide fade or a nested Composite here:
                    // either would affect the already drawn foreground.
                    if (parents.length && parents[$-1].spatial && !plane.coverage.length && singleRaster(layer)) {
                        plane.pieceOpacity = plane.spatial = true;
                    }
                } else if (!parents.length) {
                    plane.distributeClip = canDistributeClip(layer, plane) || canShareGradient(layer, plane);
                    if (!plane.distributeClip && canClipPieces(layer, plane)) {
                        // Stencil each part inside ONE composite. The parent
                        // fade now affects the finished source-over result.
                        plane.finalFade = false;
                        plane.clipPieces = plane.spatial = true;
                        live = plane.opacity / 255.0f;
                    } else if (plane.finalFade || prepareUniformFade(layer, plane)) {
                        // Keep each child on its own composite surface. The
                        // root mask is drawn last, once, after source-over.
                        finalFade = dynamicGroups = plane.spatial = true;
                        foreach (ref v; plane.coverage)
                            v = cast(ubyte)((v * plane.opacity + 127) / 255);
                    } else live = liveOpacity(layer, plane);
                }
                else if (parents[$-1].spatial && !plane.coverage.length && singleRaster(layer)) {
                    // Keep the folder node. Apply its factor once on the
                    // editable piece instead of rewriting texture alpha.
                    plane.pieceOpacity = plane.spatial = true;
                }
                else if (!plane.coverage.length && parents[$-1].spatial &&
                         parents[$-1].coverage.length && !parents[$-1].rect.defaultColor &&
                         (cast(Composite)n) !is null &&
                         (layer.parent.children[$-1] is layer || canDrawBehind(layer.parent))) {
                    if (layer.parent.children[$-1] !is layer)
                        orderBackground(layer.parent);
                    // The group slot follows its children and precedes every
                    // sibling. The enclosing composite isolates the background.
                    plane.rect = parents[$-1].rect;
                    plane.finalFade = plane.spatial = true;
                    finalFade = true;
                }
                else if (parents.length == 1) {
                    if (parents[0].clipPieces) {
                        if (plane.rect.defaultColor) alignToRoot(plane, parents[0]);
                        plane.pieceStencil = plane.spatial = true;
                    } else if (parents[0].finalFade) {
                        alignToRoot(plane, parents[0]);
                        plane.spatial = true;
                        live = plane.opacity / 255.0f;
                    }
                    else live = pairedOpacity(layer, parents[0], plane);
                }
            }
            if (live >= 0) {
                dynamicGroups = true;
                // Only consume factors after a live composite is confirmed.
                // Keep the folder nodes, and leave single-piece opacity to
                // the editable part. The layout holds private layer copies.
                auto branch = layer;
                while (branch.children.length == 1) {
                    branch = branch.children[0];
                    if (!branch.isLayerGroup || branch.psdLayerRef.layerMask.length ||
                        singleRaster(branch)) break;
                    live *= branch.psdLayerRef.opacity / 255.0f;
                    branch.psdLayerRef.opacity = 255;
                }
            }
            bool shown = (layer.psdLayerRef.flags & LayerFlags.Visible) == 0;
            bool pushed = layer.isLayerGroup && plane !is null;
            if (pushed) parents ~= plane;
            scope(exit) if (pushed) {
                activePixels -= plane.allocated;
                parents.length--;
            }
            
            Node child;
            if (layer.isLayerGroup) {
                if (live >= 0) {
                    auto surface = new Composite(null);
                    surface.blendingMode = BlendMode.Normal;
                    surface.opacity = live;
                    child = surface;
                } else if (layer.psdLayerRef.blendModeKey == BlendingMode.PassThrough || layer.psdLayerRef.blendModeKey == BlendingMode.Normal) {
                    if (settings.keepStructure) child = new Node(cast(Node)null);
                } else {
                    child = new Composite(null);
                    (cast(Composite)child).blendingMode = layer.blendMode;
                }
            } else {
                
                readPixels(input, layer.psdLayerRef);
                visits += cast(ulong)layer.psdLayerRef.width * layer.psdLayerRef.height *
                          (parents.length + (plane !is null ? 1 : 0));
                enforce(visits <= 256_000_000, "Máscaras aninhadas excedem o limite de processamento.");
                if (plane !is null) applyMask(layer.psdLayerRef, plane, true, activePixels);
                // Hidden ancestors must not obscure siblings outside their group.
                bool contributes = shown;
                size_t depth = parents.length;
                for (auto ancestor = layer.parent; ancestor !is null; ancestor = ancestor.parent) {
                    if (ancestor.psdLayerRef.layerMask.length || ancestor.psdLayerRef.opacity != 255) {
                        auto parentPlane = parents[--depth];
                        if (!parentPlane.spatial)
                            applyMask(layer.psdLayerRef, parentPlane, contributes, activePixels);
                    }
                    if ((ancestor.psdLayerRef.flags & LayerFlags.Visible) != 0) contributes = false;
                }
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


                part.enabled = shown && visible;
                part.opacity = (cast(float)layer.psdLayerRef.opacity)/255;
                part.blendingMode = layer.behindZ > 0 ? BlendMode.DestinationOver : layer.blendMode;

                if (parents.length && parents[$-1].pieceOpacity)
                    part.opacity = part.opacity * (parents[$-1].opacity / 255.0f);
                if (parents.length && parents[$-1].pieceStencil) {
                    auto clip = parents[$-1];
                    part.opacity = part.opacity * (cast(float)clip.opacity * clip.stencilLevel) / 65025.0f;
                    // One stationary source per subgroup, also after INX reload.
                    if (clip.stencilSource is null) {
                        foreach (ref value; clip.coverage)
                            if (value) value = 255;
                        attachCoverage(n, clip, docCenter, layer.parent.getLayerPath(), part);
                    } else {
                        auto source = clip.stencilSource;
                        part.masks ~= MaskBinding(source.uuid, MaskingMode.Mask, source);
                    }
                }
                child = part;
            }

            if (child) {
                if (layer.isLayerGroup) child.enabled = shown && visible;
                child.name = layer.name;
                child.zSort = layer.behindZ > 0 ? layer.behindZ : -cast(float)layer.index;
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
                        recurseAdd(n, sublayer, visible && shown);
                    }
                }
            }
            // A sole subgroup can consume its parent mask during recursion.
            if (plane !is null && !plane.spatial && (live < 0 || plane.coverage.length)) baked = true;
            if (plane !is null && plane.finalFade && !plane.clipPieces)
                attachCoverage(child, plane, docCenter, layer.getLayerPath());
            else if (live >= 0 && plane.spatial && plane.coverage.length)
                attachCoverage(cast(Composite)child, plane, docCenter, layer.getLayerPath());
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
        auto confirmation = new ConfirmPSD(puppet, file, baked, dynamicGroups, finalFade);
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
