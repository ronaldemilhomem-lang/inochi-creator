/*
    Copyright © 2026, InochiVTuber
    Distributed under the 2-Clause BSD License, see LICENSE file.
*/
/**
    InochiVTuber B02: cut, copy, paste, duplicate and delete of the selected nodes.
*/
module creator.actions.nodeclip;
import creator.core.actionstack;
import creator.actions;
import creator;
import inochi2d;
import i18n;
import std.algorithm : canFind, filter, any;
import std.array : array;
import std.format;
import std.string : stripRight;

private {
    // Copies which are not part of any puppet, pasting copies them again.
    Node[] clipboard;

    // The textures belong to this puppet, so its nodes can't be pasted in to another one.
    Puppet clipboardPuppet;

    bool isInside(Node node, Node[] others) {
        for (Node p = node.parent; p !is null; p = p.parent) {
            if (others.any!(o => o is p)) return true;
        }
        return false;
    }

    /// Selected nodes without the ones which are inside of another selected node
    Node[] topSelection() {
        Node root = incActivePuppet().root;
        Node[] selected = incSelectedNodes().filter!(n => n !is null && n !is root).array;
        return selected.filter!(n => !isInside(n, selected)).array;
    }

    Node[] copyAll(Node[] nodes) {
        Node[] copies;
        foreach(node; nodes) {

            // Cameras are not copied
            if (Node copy = recursiveDuplicate(node)) copies ~= copy;
        }
        return copies;
    }

    void place(Node node, Node parent, size_t offset) {
        Transform transform = node.localTransform;
        float zSort = node.relZSort;
        node.reparent(parent, offset);
        node.localTransform = transform;
        node.relZSort = zSort;
        node.transformChanged();
    }

    void addWithHistory(Node[] nodes, Node[] parents, size_t[] offsets) {
        if (nodes.length == 0) return;
        foreach(i, node; nodes) place(node, parents[i], offsets[i]);
        incActivePuppet().rescanNodes();
        incActionPush(new NodesAddedAction(nodes, parents, offsets));

        incSelectNode(null);
        foreach(node; nodes) incAddSelectNode(node);
    }
}

/**
    Gets whether the structure of the puppet can be edited right now
*/
bool incCanEditNodes() {
    return incEditMode() == EditMode.ModelEdit && incArmedParameter() is null;
}

/**
    Gets whether there's something to cut, copy, duplicate or delete
*/
bool incHasNodeSelection() {
    return incCanEditNodes() && topSelection().length > 0;
}

/**
    Gets whether there's something to paste
*/
bool incCanPasteNodes() {
    return incCanEditNodes() && clipboard.length > 0 && clipboardPuppet is incActivePuppet();
}

/**
    Copies the selected nodes
*/
void incCopySelectedNodes() {
    if (!incHasNodeSelection()) return;
    Node[] copies = copyAll(topSelection());
    if (copies.length == 0) return;
    clipboard = copies;
    clipboardPuppet = incActivePuppet();
}

/**
    Copies the selected nodes and removes them
*/
void incCutSelectedNodes() {
    if (!incHasNodeSelection()) return;

    // A camera doesn't get in to the clipboard, cutting it would lose it.
    if (copyAll(topSelection()).length != topSelection().length) return;
    incCopySelectedNodes();
    incDeleteSelectedNodes();
}

/**
    Pastes in to the selected node, or in to the root if there's none
*/
void incPasteNodes() {
    if (!incCanPasteNodes()) return;
    Node parent = incSelectedNode();
    Node[] copies = copyAll(clipboard);
    Node[] parents;
    size_t[] offsets;
    foreach(i, copy; copies) {
        parents ~= parent;
        offsets ~= parent.children.length+i;
    }
    addWithHistory(copies, parents, offsets);
}

/**
    Duplicates the selected nodes, each copy is placed after its original
*/
void incDuplicateSelectedNodes() {
    if (!incHasNodeSelection()) return;
    Node[] copies;
    Node[] parents;
    size_t[] offsets;
    foreach(node; topSelection()) {
        Node copy = recursiveDuplicate(node);
        if (copy is null) continue;

        // The copies already in the list are not in the puppet yet
        size_t before;
        foreach(i, parent; parents) if (parent is node.parent && offsets[i] <= node.getIndexInParent()+before) before++;
        copies ~= copy;
        parents ~= node.parent;
        offsets ~= node.getIndexInParent()+before+1;
    }
    addWithHistory(copies, parents, offsets);
}

/**
    Deletes the selected nodes
*/
void incDeleteSelectedNodes() {
    if (!incHasNodeSelection()) return;
    Node[] nodes = topSelection();

    // Make sure we don't keep selecting nodes we've removed
    incSelectNode(null);
    if (nodes.length == 1) incDeleteChildWithHistory(nodes[0]);
    else incDeleteChildrenWithHistory(nodes);
}

/**
    Action for nodes which have just been added to the puppet
*/
class NodesAddedAction : Action {
private:
    Node[] nodes;
    Node[] parents;
    size_t[] offsets;
    Transform[] transforms;
    float[] zSorts;

    static void deselect(Node node) {
        if (incNodeInSelection(node)) incRemoveSelectNode(node);
        foreach(child; node.children) deselect(child);
    }

public:
    this(Node[] nodes, Node[] parents, size_t[] offsets) {
        this.nodes = nodes;
        this.parents = parents;
        this.offsets = offsets;
        foreach(node; nodes) {
            transforms ~= node.localTransform;
            zSorts ~= node.relZSort;
        }
    }

    void rollback() {
        foreach_reverse(node; nodes) {
            deselect(node);
            node.parent = null;
        }
        incActivePuppet().rescanNodes();
    }

    void redo() {
        foreach(i, node; nodes) {
            node.localTransform = transforms[i];
            node.relZSort = zSorts[i];
            place(node, parents[i], offsets[i]);
        }
        incActivePuppet().rescanNodes();
    }

    string describe() {
        return _("Created %s").format(nodes.length == 1 ? nodes[0].name.stripRight("\0") : _("nodes"));
    }

    string describeUndo() { return describe(); }
    string getName() { return this.stringof; }
    bool merge(Action other) { return false; }
    bool canMerge(Action other) { return false; }
}
