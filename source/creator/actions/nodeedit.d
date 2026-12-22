/*
    Copyright © 2026, InochiVTuber contributors
    Distributed under the 2-Clause BSD License, see LICENSE file.
    SPDX-License-Identifier: BSD-2-Clause

    Node edits which used to change the puppet without going through the action stack.
*/
module creator.actions.nodeedit;
import creator.core.actionstack;
import creator.actions;
import creator.ext;
import creator;
import inochi2d;
import std.algorithm.searching : any, canFind;
import std.format;
import std.string : fromStringz, toStringz;
import i18n;

/**
    Copies a name in to memory of its own.

    ImGui edits node names in place, so names can't share memory with the history.
    The copy is followed by a null byte, else the text field would append one to the name.
*/
private string copyName(string name) {
    return (name.toStringz.fromStringz ~ '\0')[0..$-1];
}

/**
    An action which can neither be merged nor needs more than its description
*/
abstract class SingleAction : Action {
    string getName() { return this.classinfo.name; }
    bool merge(Action other) { return false; }
    bool canMerge(Action other) { return false; }
}

/**
    Action which keeps textures the puppet may not be using anymore.
*/
interface TextureHoldingAction {
    /**
        Adds the textures this action holds on to to the set
    */
    void collectTextures(ref bool[Texture] held);
}

//
//  NAME
//

private uint renameSession;

/**
    Starts a new rename, further changes to the name become a single action.
*/
void incBeginRename() {
    renameSession++;
}

/**
    Action for the name of a node
*/
class NodeRenameAction : Action {
private:
    uint session;

public:
    Node self;
    string oldName;
    string newName;

    this(Node self, string oldName) {
        this.self = self;
        this.oldName = copyName(oldName);
        this.newName = copyName(self.name);
        this.session = renameSession;
    }

    void rollback() { self.name = copyName(oldName); }
    void redo() { self.name = copyName(newName); }

    string describe() { return _("Renamed %s to %s").format(oldName, newName); }
    string describeUndo() { return _("Renamed %s to %s").format(newName, oldName); }
    string getName() { return this.stringof; }

    bool canMerge(Action other) {
        auto next = cast(NodeRenameAction)other;
        return next !is null && next.self is self && next.session == session;
    }

    bool merge(Action other) {
        if (!canMerge(other)) return false;
        newName = (cast(NodeRenameAction)other).newName;
        return true;
    }
}

//
//  BLENDING, VISIBILITY AND MESHGROUP PROPAGATION
//

/**
    Changes the blending mode of a Part or Composite with history
*/
void incSetBlendingMode(T)(T node, BlendMode mode) if (is(T : Part) || is(T : Composite)) {
    if (node.blendingMode == mode) return;
    auto action = new BlendingModeAction(node, &node.blendingMode, mode);
    action.redo();
    incActionPush(action);
}

/**
    Action for the blending mode of a node
*/
class BlendingModeAction : SingleAction {
private:
    BlendMode* target;

public:
    Node self;
    BlendMode oldMode;
    BlendMode newMode;

    this(Node self, BlendMode* target, BlendMode newMode) {
        this.self = self;
        this.target = target;
        this.oldMode = *target;
        this.newMode = newMode;
    }

    void rollback() { *target = oldMode; }
    void redo() { *target = newMode; }

    string describe() { return _("%s->%s changed to %s").format(self.name, _("Blending"), newMode); }
    string describeUndo() { return _("%s->%s changed from %s").format(self.name, _("Blending"), oldMode); }
}

/**
    Shows or hides a node with history
*/
void incSetNodeEnabled(Node node, bool enabled) {
    if (node.enabled == enabled) return;
    auto action = new NodeActiveAction();
    action.self = node;
    action.newState = enabled;
    action.redo();
    incActionPush(action);
}

/**
    Sets whether MeshGroups deform the children of a composite, with history
*/
void incSetPropagateMeshGroup(Composite node, bool propagate) {
    if (node.propagateMeshGroup == propagate) return;
    auto action = new PropagateMeshGroupAction(node, propagate);
    action.redo();
    incActionPush(action);
}

/**
    Action for whether MeshGroups deform the children of a composite
*/
class PropagateMeshGroupAction : SingleAction {
private:
    void apply(bool propagate) {
        self.propagateMeshGroup = propagate;
        if (self.parent is null) return;

        // Reparenting to the same parent makes the MeshGroups above notice the change,
        // the node itself should stay exactly where it is.
        Transform transform = self.localTransform;
        float zSort = self.relZSort;
        self.reparent(self.parent, self.getIndexInParent());
        self.localTransform = transform;
        self.relZSort = zSort;
        self.transformChanged();
    }

public:
    Composite self;
    bool newState;

    this(Composite self, bool newState) {
        this.self = self;
        this.newState = newState;
    }

    void rollback() { apply(!newState); }
    void redo() { apply(newState); }

    string describe() { return _("%s->%s changed to %s").format(self.name, _("Propagate MeshGroup"), newState); }
    string describeUndo() { return _("%s->%s changed from %s").format(self.name, _("Propagate MeshGroup"), !newState); }
}

//
//  ADDING NODES
//

/**
    Duplicates a node with history, the copy is placed after the original.

    Returns null if the node can't be duplicated.
*/
Node incDuplicateNode(Node node) {
    Node copy = recursiveDuplicate(node);
    if (copy is null) return null;

    Transform transform = copy.localTransform;
    float zSort = copy.relZSort;
    copy.reparent(node.parent, node.getIndexInParent()+1);
    copy.localTransform = transform;
    copy.relZSort = zSort;
    copy.transformChanged();
    incActivePuppet().rescanNodes();
    incActionPush(new NodeAddedAction(copy));
    return copy;
}

/**
    Action for a node which has just been added to the puppet
*/
class NodeAddedAction : SingleAction {
private:
    size_t offset;
    Transform transform;
    float zSort;

    static void deselect(Node node) {
        if (incNodeInSelection(node)) incRemoveSelectNode(node);
        foreach(child; node.children) deselect(child);
    }

public:
    Node self;
    Node parent;

    this(Node self) {
        this.self = self;
        this.parent = self.parent;
        this.offset = self.getIndexInParent();
        this.transform = self.localTransform;
        this.zSort = self.relZSort;
    }

    void rollback() {
        deselect(self);
        self.parent = null;
        incActivePuppet().rescanNodes();
    }

    void redo() {
        self.reparent(parent, offset);
        self.localTransform = transform;
        self.relZSort = zSort;
        self.transformChanged();
        incActivePuppet().rescanNodes();
    }

    string describe() { return _("Created %s").format(self.name); }
    string describeUndo() { return _("Created %s").format(self.name); }
}

//
//  ORIGIN
//

/**
    Moves the origin of a node, and of the nodes in it, to the center of what they contain.
    What gets drawn does not move.
*/
void incRecalculateNodeOrigin(Node node) {
    auto action = new RecalculateOriginAction(node);
    recalculateNodeOrigin(node);
    action.updateNewState();
    if (action.hasChanged()) incActionPush(action);
}

private void recalculateNodeOrigin(Node node) {
    auto mgroup = cast(MeshGroup)node;
    auto drawable = cast(Drawable)node;

    foreach (child; node.children) {
        recalculateNodeOrigin(child);
    }
    if (mgroup !is null || drawable is null) {
        vec4 bounds;
        vec4[] childTranslations;
        if (node.children.length > 0) {
            bounds = node.children[0].getCombinedBounds();
            foreach (child; node.children) {
                auto cbounds = child.getCombinedBounds();
                bounds.x = min(bounds.x, cbounds.x);
                bounds.y = min(bounds.y, cbounds.y);
                bounds.z = max(bounds.z, cbounds.z);
                bounds.w = max(bounds.w, cbounds.w);
                childTranslations ~= child.transform.matrix() * vec4(0, 0, 0, 1);
            }
        } else {
            bounds = node.transform.translation.xyxy;
        }
        vec2 center = (bounds.xy + bounds.zw) / 2;
        if (node.parent !is null) {
            center = (node.parent.transform.matrix.inverse * vec4(center, 0, 1)).xy;
        }
        auto diff = center - node.localTransform.translation.xy;
        node.localTransform.translation.x = center.x;
        node.localTransform.translation.y = center.y;
        node.transformChanged();
        if (mgroup !is null) {
            foreach (ref v; mgroup.vertices) {
                v -= diff;
            }
            mgroup.clearCache();
        }
        foreach (i, child; node.children) {
            child.localTransform.translation = (node.transform.matrix.inverse * childTranslations[i]).xyz;
            child.transformChanged();
        }
    }
}

/**
    Action for recalculating the origin of a node, create it before the change.
*/
class RecalculateOriginAction : SingleAction {
private:
    struct State {
        Node node;
        vec3 translation;

        // Only for MeshGroups
        vec2[] vertices;
    }
    State[] oldState;
    State[] newState;

    static State[] capture(Node node) {
        auto mgroup = cast(MeshGroup)node;
        State[] states = [State(node, node.localTransform.translation, mgroup is null ? null : mgroup.vertices.dup)];
        foreach(child; node.children) states ~= capture(child);
        return states;
    }

    void apply(State[] states) {
        foreach(ref state; states) {
            state.node.localTransform.translation = state.translation;
            if (auto mgroup = cast(MeshGroup)state.node) {
                mgroup.vertices[] = state.vertices[];
                mgroup.clearCache();
            }
        }
        self.transformChanged();
    }

public:
    Node self;

    this(Node self) {
        this.self = self;
        this.oldState = capture(self);
    }

    void updateNewState() { newState = capture(self); }
    bool hasChanged() { return oldState != newState; }

    void rollback() { apply(oldState); }
    void redo() { apply(newState); }

    string describe() { return _("Recalculated origin of %s").format(self.name); }
    string describeUndo() { return _("Restored origin of %s").format(self.name); }
}

//
//  TEXTURES
//

/// Makes the puppet notice that its parts use other textures
private void refreshTextures(Puppet puppet) {
    puppet.rescanNodes();
    puppet.populateTextureSlots();
    puppet.updateTextureState();
}

/**
    Action for the textures of parts, create it before the change.
*/
class PartTexturesAction : SingleAction, TextureHoldingAction {
private:
    alias Slots = Texture[TextureUsage.COUNT];
    Part[] parts;
    Slots[] oldTextures;
    Slots[] newTextures;

    Slots[] capture() {
        auto slots = new Slots[parts.length];
        foreach(i, part; parts) slots[i] = part.textures;
        return slots;
    }

    void apply(Slots[] slots) {
        foreach(i, part; parts) part.textures = slots[i];
        refreshTextures(incActivePuppet());
    }

public:
    this(Part[] parts) {
        this.parts = parts;
        this.oldTextures = capture();
    }

    void updateNewState() { newTextures = capture(); }

    bool hasChanged() {
        foreach(i; 0..parts.length) {
            foreach(usage; 0..oldTextures[i].length) {
                if (oldTextures[i][usage] !is newTextures[i][usage]) return true;
            }
        }
        return false;
    }

    /**
        Finishes the action, it's only added to the history if a texture did change
    */
    void push() {
        updateNewState();
        if (hasChanged()) incActionPush(this);
    }

    void rollback() { apply(oldTextures); }
    void redo() { apply(newTextures); }

    void collectTextures(ref bool[Texture] held) {
        foreach(slots; oldTextures ~ newTextures) {
            foreach(texture; slots) if (texture) held[texture] = true;
        }
    }

    string describe() {
        if (parts.length == 1) return _("Changed textures of %s").format(parts[0].name);
        return _("Changed the puppet's textures");
    }
    string describeUndo() {
        if (parts.length == 1) return _("Restored textures of %s").format(parts[0].name);
        return _("Restored the puppet's textures");
    }
}

/**
    Creates a texture with the same contents
*/
Texture incDuplicateTexture(Texture texture) {
    return new Texture(texture.getTextureData(), texture.width, texture.height, texture.channels, texture.channels);
}

/**
    Replaces textures everywhere in the active puppet with history
*/
void incReplaceTextures(Texture[Texture] replacements) {
    auto parts = incActivePuppet().getAllParts();
    auto action = new PartTexturesAction(parts);
    foreach(part; parts) {
        foreach(ref texture; part.textures) {
            if (texture is null) continue;
            if (auto replacement = texture in replacements) texture = *replacement;
        }
    }
    refreshTextures(incActivePuppet());
    action.push();
}

//
//  MERGING IMAGES
//

/**
    Action for merging a layered image in to the puppet, create it before the change.
*/
class MergeLayersAction : SingleAction, TextureHoldingAction {
private:
    struct State {
        string name;
        string layerPath;
        Transform transform;
        Texture[TextureUsage.COUNT] textures;
        MeshData mesh;
    }
    Part[] parts;
    State[] oldState;
    State[] newState;
    NodeAddedAction[] added;

    static MeshData copyMesh(ref MeshData mesh) {
        MeshData copy = mesh;
        copy.vertices = mesh.vertices.dup;
        copy.uvs = mesh.uvs.dup;
        copy.indices = mesh.indices.dup;
        return copy;
    }

    State[] capture() {
        State[] states;
        foreach(part; parts) {
            auto expart = cast(ExPart)part;
            states ~= State(
                copyName(part.name),
                expart ? expart.layerPath : null,
                part.localTransform,
                part.textures,
                copyMesh(part.getMesh())
            );
        }
        return states;
    }

    void apply(State[] states) {
        foreach(i, part; parts) {
            part.name = copyName(states[i].name);
            if (auto expart = cast(ExPart)part) expart.layerPath = states[i].layerPath;
            part.localTransform = states[i].transform;
            part.textures = states[i].textures;
            auto mesh = copyMesh(states[i].mesh);
            part.rebuffer(mesh);
        }
        incActivePuppet().root.transformChanged();
        refreshTextures(incActivePuppet());
    }

public:
    this() {
        parts = incActivePuppet().getAllParts();
        oldState = capture();
    }

    /**
        Finishes the action and adds it to the history.
        `newNodes` are the nodes which were added, in the order they were added.
    */
    void push(Node[] newNodes) {
        foreach(node; newNodes) added ~= new NodeAddedAction(node);
        newState = capture();
        incActionPush(this);
    }

    void rollback() {
        foreach_reverse(action; added) action.rollback();
        apply(oldState);
    }

    void redo() {
        foreach(action; added) action.redo();
        apply(newState);
    }

    void collectTextures(ref bool[Texture] held) {
        foreach(state; oldState ~ newState) {
            foreach(texture; state.textures) if (texture) held[texture] = true;
        }
        foreach(action; added) {
            if (auto part = cast(Part)action.self) {
                foreach(texture; part.textures) if (texture) held[texture] = true;
            }
        }
    }

    string describe() { return _("Merged image layers"); }
    string describeUndo() { return _("Removed merged image layers"); }
}

//
//  NODE IDS
//

/**
    Action for regenerating node IDs, create it before the change.
*/
class NodeIDsAction : SingleAction {
private:
    Node[] nodes;
    uint[] oldIDs;
    uint[] newIDs;

    void collect(Node node) {
        nodes ~= node;
        foreach(child; node.children) collect(child);
    }

    uint[] capture() {
        uint[] ids;
        foreach(node; nodes) ids ~= node.uuid;
        return ids;
    }

    void apply(uint[] ids) {
        foreach(i, node; nodes) node.forceSetUUID(ids[i]);
        updateMasks();
        incActivePuppet().rescanNodes();
    }

    // A mask is saved by the ID of its source, kept apart from the source itself.
    // Left with an old ID, it finds no node when the project is opened again and is dropped.
    void updateMasks() {
        void update(MaskBinding[] masks) {
            foreach(ref mask; masks) {
                if (mask.maskSrc !is null) mask.maskSrcUUID = mask.maskSrc.uuid;
            }
        }

        Node root = incActivePuppet().root;
        foreach(part; incActivePuppet().findNodesType!Part(root)) update(part.masks);
        foreach(composite; incActivePuppet().findNodesType!Composite(root)) update(composite.masks);
    }

public:
    this(Node root) {
        collect(root);
        oldIDs = capture();
    }

    void push() {
        updateMasks();
        newIDs = capture();
        incActionPush(this);
    }

    void rollback() { apply(oldIDs); }
    void redo() { apply(newIDs); }

    string describe() { return _("Regenerated node IDs"); }
    string describeUndo() { return _("Restored node IDs"); }
}
