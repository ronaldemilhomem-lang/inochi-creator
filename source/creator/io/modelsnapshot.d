/*
    Copyright © 2026, InochiVTuber contributors
    Distributed under the 2-Clause BSD License, see LICENSE file.

    Authors: InochiVTuber contributors.
*/
module creator.io.modelsnapshot;

import core.memory : GC;
import imagefmt : IF_TGA, write_image_mem;
import inochi2d;
import inochi2d.fmt.binfmt;
import inochi2d.fmt.serialize : inToJson;
import inochi2d.ver : IN_VERSION;
import std.array : appender;
import std.bitmanip : nativeToBigEndian;
import std.exception : enforce;

private struct TextureSnapshot {
    int width;
    int height;
    int channels;
    ubyte[] pixels;
}

/// Above this the textures are written while they are read, which stops the window but needs far less memory.
private enum size_t MAX_PIXELS = 512*1024*1024;

/**
    Copies everything a save needs out of the puppet, call it in the main thread.

    The delegate it returns gives the same bytes as inWriteINPPuppetMemory at the moment of the
    copy. It can run in another thread while the puppet is being edited.
*/
ubyte[] delegate() incSnapshotModel(Puppet puppet) {
    size_t total;
    foreach (texture; puppet.textureSlots) total += cast(size_t)texture.width*texture.height*texture.channels;
    if (total > MAX_PIXELS) {
        ubyte[] data = inWriteINPPuppetMemory(puppet);
        return () => data;
    }

    // Textures are only stored as slots in this mode, and only the SDK can turn it on.
    if (!inIsINPMode()) inWriteINPPuppetMemory(new Puppet);

    puppet.meta.version_ = IN_VERSION;
    string json = inToJson(puppet);

    TextureSnapshot[] textures;
    foreach (texture; puppet.textureSlots) {
        textures ~= TextureSnapshot(texture.width, texture.height, texture.channels, texture.getTextureData());
    }

    string[] names;
    ubyte[][] payloads;
    foreach (name, payload; puppet.extData) {
        names ~= name;
        payloads ~= payload.dup;
    }

    return () => buildModel(json, textures, names, payloads);
}

private ubyte[] buildModel(string json, TextureSnapshot[] textures, string[] names, ubyte[][] payloads) {
    auto app = appender!(ubyte[]);
    void number(size_t value) {
        enforce(value <= uint.max, "The model is too big for the file format");
        app ~= nativeToBigEndian(cast(uint)value)[];
    }

    app ~= MAGIC_BYTES;
    number(json.length);
    app ~= cast(const(ubyte)[])json;

    app ~= TEX_SECTION;
    number(textures.length);
    foreach (ref texture; textures) {
        int error;
        ubyte[] tga = write_image_mem(IF_TGA, texture.width, texture.height, texture.pixels, texture.channels, error);
        enforce(error == 0, "A texture could not be written");
        number(tga.length);
        app ~= cast(ubyte)IN_TEX_TGA;
        app ~= tga;

        // Nobody else has these pixels, and together they are much bigger than the file.
        GC.free(texture.pixels.ptr);
        texture.pixels = null;
    }

    if (names.length > 0) {
        app ~= EXT_SECTION;
        number(names.length);
        foreach (i, name; names) {
            number(name.length);
            app ~= cast(const(ubyte)[])name;
            number(payloads[i].length);
            app ~= payloads[i];
        }
    }
    return app.data;
}
