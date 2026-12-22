/*
    Copyright © 2020-2023, Inochi2D Project
    Distributed under the 2-Clause BSD License, see LICENSE file.
    
    Authors: Luna Nielsen
*/
module creator.utils.repair;
import creator.actions.nodeedit;
import inochi2d;

/**
    Attempts to repair a corrupt puppet
*/
void incAttemptRepairPuppet(Puppet p) {

    // Attempt to repair node IDs
    incRegenerateNodeIDs(p.root);

    // Finish off by rescanning nodes.
    p.rescanNodes();
}

/**
    Attempts to repair puppet IDs
*/
void incRegenerateNodeIDs(Node n) {
    auto action = new NodeIDsAction(n);
    regenerateNodeIDs(n);
    action.push();
}

private void regenerateNodeIDs(Node n) {
    foreach(child; n.children) {
        regenerateNodeIDs(child);
    }

    // Force a new UUID
    n.forceSetUUID(inCreateUUID());
}

void incPremultTextures(Puppet p) {
    Texture[Texture] replacements;
    foreach(texture; p.textureSlots) {

        // Without an alpha channel there's nothing to multiply by.
        if (texture.channels != 4) continue;

        ubyte[] data = texture.getTextureData();
        inTexPremultiply(data);
        replacements[texture] = new Texture(data, texture.width, texture.height);
    }
    incReplaceTextures(replacements);
}