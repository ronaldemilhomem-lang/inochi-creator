// SPDX-License-Identifier: BSD-2-Clause
// Test-only Linux EGL host for the unmodified SDK from BASE.lock.
// No editor UI, camera, Session or Windows acceptance is exercised here.
import inochi2d;
import bindbc.opengl;
import core.sys.posix.dlfcn;
import std.exception : enforce;
import std.string : fromStringz, toStringz;
import std.stdio;
import std.json;
import std.process : environment;

alias Handle = void*;
alias U32 = uint;
alias I32 = int;
alias PlatformDisplay = extern(C) Handle function(U32, Handle, const(void)*);
alias Initialize = extern(C) U32 function(Handle, I32*, I32*);
alias BindAPI = extern(C) U32 function(U32);
alias ChooseConfig = extern(C) U32 function(Handle, const(I32)*, Handle*, I32, I32*);
alias CreateSurface = extern(C) Handle function(Handle, Handle, const(I32)*);
alias CreateContext = extern(C) Handle function(Handle, Handle, Handle, const(I32)*);
alias MakeCurrent = extern(C) U32 function(Handle, Handle, Handle, Handle);
alias Destroy = extern(C) U32 function(Handle, Handle);
alias Terminate = extern(C) U32 function(Handle);

T symbol(T)(Handle lib, string name) {
    auto fn = cast(T)dlsym(lib, name.toStringz);
    enforce(fn !is null, "Missing EGL entry: " ~ name);
    return fn;
}

double clockForTest() { return 0; }

void main(string[] args) {
    enforce(args.length == 3, "Usage: inspect_model input.inx output-roundtrip.inx");
    auto lib = dlopen("libEGL.so.1", RTLD_NOW | RTLD_LOCAL);
    enforce(lib !is null, "libEGL.so.1 unavailable");
    scope(exit) dlclose(lib);
    auto display = symbol!PlatformDisplay(lib, "eglGetPlatformDisplay")(0x31DD, null, null);
    I32 major, minor;
    enforce(symbol!Initialize(lib, "eglInitialize")(display, &major, &minor) != 0, "eglInitialize failed");
    auto terminate = symbol!Terminate(lib, "eglTerminate");
    scope(exit) terminate(display);
    enforce(symbol!BindAPI(lib, "eglBindAPI")(0x30A2) != 0, "OpenGL API unavailable");
    I32[] configAttrs = [0x3033, 1, 0x3040, 8, 0x3024, 8, 0x3023, 8, 0x3022, 8, 0x3021, 8, 0x3038];
    Handle config;
    I32 count;
    enforce(symbol!ChooseConfig(lib, "eglChooseConfig")(display, configAttrs.ptr, &config, 1, &count) != 0 && count == 1,
            "No EGL OpenGL pbuffer config");
    I32[] surfaceAttrs = [0x3057, 64, 0x3056, 64, 0x3038];
    auto surface = symbol!CreateSurface(lib, "eglCreatePbufferSurface")(display, config, surfaceAttrs.ptr);
    enforce(surface !is null, "eglCreatePbufferSurface failed");
    auto destroySurface = symbol!Destroy(lib, "eglDestroySurface");
    scope(exit) destroySurface(display, surface);
    I32[] contextAttrs = [0x3098, 3, 0x30FB, 2, 0x30FD, 1, 0x3038];
    auto context = symbol!CreateContext(lib, "eglCreateContext")(display, config, null, contextAttrs.ptr);
    enforce(context !is null, "eglCreateContext failed");
    auto destroyContext = symbol!Destroy(lib, "eglDestroyContext");
    scope(exit) destroyContext(display, context);
    auto makeCurrent = symbol!MakeCurrent(lib, "eglMakeCurrent");
    enforce(makeCurrent(display, surface, surface, context) != 0, "eglMakeCurrent failed");
    scope(exit) makeCurrent(display, null, null, null);
    // The pinned binding chooses EGL through its Wayland route. No display server is used.
    environment["XDG_SESSION_TYPE"] = "wayland";
    auto gl = loadOpenGL();
    enforce(gl >= GLSupport.gl32, "OpenGL 3.2 loader/context unavailable");
    stderr.writeln("Q01 stage=OpenGL-loaded support=", gl);
    auto renderer = cast(string)glGetString(GL_RENDERER).fromStringz.dup;
    auto versionName = cast(string)glGetString(GL_VERSION).fromStringz.dup;
    stderr.writeln("Q01 stage=context renderer=", renderer, " version=", versionName);
    inInit(&clockForTest);
    stderr.writeln("Q01 stage=SDK-initialized");
    auto puppet = inLoadPuppet(args[1]);
    stderr.writeln("Q01 stage=loaded");
    auto nodes = puppet.findNodesType!Part(puppet.root);
    size_t vertices, triangles, bindings;
    foreach(part; nodes) {
        vertices += part.getMesh().vertices.length;
        triangles += part.getMesh().indices.length / 3;
    }
    foreach(param; puppet.parameters) foreach(binding; param.bindings) {
        enforce(binding.getNode() !is null, "Unresolved parameter binding");
        bindings++;
    }
    inWriteINPPuppet(puppet, args[2]);
    auto reopened = inLoadPuppet(args[2]);
    enforce(inToJson(puppet) == inToJson(reopened), "Roundtrip changed normalized SDK state");
    enforce(reopened.findNodesType!Part(reopened.root).length == nodes.length, "Roundtrip lost parts");
    enforce(reopened.parameters.length == puppet.parameters.length, "Roundtrip lost parameters");
    enforce(reopened.textureSlots.length == puppet.textureSlots.length, "Roundtrip lost textures");
    foreach(i, tex; puppet.textureSlots) {
        enforce(tex.getTextureData() == reopened.textureSlots[i].getTextureData(), "Roundtrip changed texture pixels");
    }
    JSONValue result = JSONValue([
        "layers": JSONValue(nodes.length), "vertices": JSONValue(vertices), "triangles": JSONValue(triangles),
        "parameters": JSONValue(puppet.parameters.length), "bindings": JSONValue(bindings),
        "textures": JSONValue(puppet.textureSlots.length), "renderer": JSONValue(renderer),
        "gl_version": JSONValue(versionName), "sdk_roundtrip": JSONValue(true),
        "normalized_state_equal": JSONValue(true), "texture_pixels_equal": JSONValue(true),
        "editor_ui_validated": JSONValue(false), "windows_validated": JSONValue(false)
    ]);
    writeln("Q01_JSON=", result.toString());
}
