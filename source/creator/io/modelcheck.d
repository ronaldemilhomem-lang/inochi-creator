/*
    Copyright © 2026, InochiVTuber contributors
    Distributed under the 2-Clause BSD License, see LICENSE file.

    Authors: InochiVTuber contributors.
*/
module creator.io.modelcheck;

import inochi2d;
import inochi2d.core.nodes.common;
import std.exception : enforce;
import std.format : format;
import i18n;

/**
    Checks a freshly loaded puppet for mesh data the SDK accepts when loading, but which
    throws on the first update and takes the whole editor down with it.

    Damaged meshes throw an exception naming the layer. A layer whose mesh is empty is valid,
    it just has nothing to draw or deform; deformations left over from an earlier mesh are
    cleared so that they match.

    Returns the names of the layers which had leftover deformations cleared.
*/
string[] incCheckLoadedPuppet(Puppet puppet) {
    foreach (drawable; puppet.findNodesType!Drawable(puppet.root)) {
        auto mesh = drawable.getMesh();
        enforce(
            mesh.vertices.length > 0 || mesh.indices.length == 0,
            _("The file is damaged: the mesh of \"%s\" has no valid vertices.").format(drawable.name)
        );
    }

    string[] cleared;
    foreach (param; puppet.parameters) {
        foreach (binding; param.bindings) {
            auto deform = cast(DeformationParameterBinding)binding;
            if (deform is null) continue;

            auto drawable = cast(Drawable)deform.getTarget().node;
            if (drawable is null) continue;

            size_t expected = drawable.vertices.length;
            foreach (ref column; deform.values) {
                foreach (ref value; column) {
                    if (value.vertexOffsets.size() == expected) continue;

                    enforce(
                        expected == 0,
                        _("The file is damaged: a deformation of \"%s\" does not match its mesh.").format(drawable.name)
                    );
                    value.clear(0);

                    import std.algorithm.searching : canFind;
                    if (!cleared.canFind(drawable.name)) cleared ~= drawable.name;
                }
            }
        }
    }
    return cleared;
}
