/* Copyright © 2026, InochiVTuber contributors. SPDX-License-Identifier: BSD-2-Clause */
module viewport;

import bindbc.loader;
import bindbc.opengl;
import creator.referencia3d.gpu;
import creator.referencia3d.modelo;
import inmath : vec2, vec3;
import inochi2d;
import std.algorithm : sort;
import std.datetime.stopwatch : StopWatch;
import std.digest : LetterCase, toHexString;
import std.digest.sha : sha256Of;
import std.exception : enforce;
import std.file : write;
import std.format : format;
import std.json : JSONValue;
import std.math : abs;
import std.stdio : writeln;
import std.string : fromStringz, toStringz;

alias GlLoader = extern (C) void* function(const(char)*);

version (Windows) {
    import bindbc.sdl;
    private SDL_Window* window;
    private SDL_GLContext context;

    private GlLoader openContext() {
        const support = loadSDL("SDL2.dll");
        enforce(support != SDLSupport.noLibrary && support != SDLSupport.badLibrary, "SDL2 indisponível");
        enforce(SDL_Init(SDL_INIT_VIDEO) == 0, SDL_GetError().fromStringz);
        enforce(SDL_GL_SetAttribute(SDL_GL_CONTEXT_PROFILE_MASK, SDL_GL_CONTEXT_PROFILE_CORE) == 0,
                SDL_GetError().fromStringz);
        enforce(SDL_GL_SetAttribute(SDL_GL_CONTEXT_MAJOR_VERSION, 3) == 0, SDL_GetError().fromStringz);
        enforce(SDL_GL_SetAttribute(SDL_GL_CONTEXT_MINOR_VERSION, 2) == 0, SDL_GetError().fromStringz);
        window = SDL_CreateWindow("P10", 0, 0, 64, 64, SDL_WINDOW_OPENGL | SDL_WINDOW_HIDDEN);
        enforce(window !is null, SDL_GetError().fromStringz);
        context = SDL_GL_CreateContext(window);
        enforce(context !is null, SDL_GetError().fromStringz);
        enforce(loadOpenGL() >= GLSupport.gl32, "OpenGL 3.2 indisponível no contexto SDL");
        return SDL_GL_GetProcAddress;
    }

    private void closeContext() {
        SDL_GL_DeleteContext(context);
        SDL_DestroyWindow(window);
        SDL_Quit();
    }
} else version (linux) {
    import contexto_gl : criaContextoGl;
    private SharedLib egl;

    private GlLoader openContext() {
        criaContextoGl();
        egl = load("libEGL.so.1");
        enforce(egl != invalidHandle, "libEGL.so.1 indisponível");
        GlLoader entry;
        bindSymbol(egl, cast(void**)&entry, "eglGetProcAddress");
        enforce(entry !is null, "eglGetProcAddress indisponível");
        return entry;
    }

    private void closeContext() {
        unload(egl);
    }
}

private enum size2D = [160, 120];
private enum size3D = [192, 160];
private enum orthographic = ReferenceProjection.orthographic;
private enum perspective = ReferenceProjection.perspective;

private void checkProjection() {
    foreach (size; [[320, 160], [160, 320]]) {
        const w = size[0], h = size[1];
        const center = vec2(w / 2f, h / 2f);
        foreach (projection; [orthographic, perspective]) {
            auto pixel(vec3 position, ReferencePose pose = ReferencePose.init) {
                return referencePixel(position, pose, projection, w, h);
            }
            enforce((pixel(vec3(0, 0, 0)) - center).length < .01, "projeção fora do centro");
            enforce(pixel(vec3(0, 0, 1), ReferencePose(90, 0, 0)).x > center.x + 30, "sentido de Y");
            enforce(pixel(vec3(0, 0, 1), ReferencePose(0, 45, 0)).y > center.y + 20, "sentido de X");
            enforce(pixel(vec3(1, 0, 0), ReferencePose(0, 0, 90)).y < center.y - 30, "sentido de Z");
            enforce(abs(pixel(vec3(1, 0, 0)).x - center.x + pixel(vec3(0, 1, 0)).y - center.y) < .01,
                    "a câmera distorce as proporções ao redimensionar");
            enforce(pixel(vec3(0, 0, 1), ReferencePose(float.nan, 0, 0)) == pixel(vec3(0, 0, 1)),
                    "ângulo não finito precisa usar o valor neutro");
        }
    }
}

private Puppet syntheticPuppet() {
    ubyte[8 * 8 * 4] pixels;
    foreach (i; 0 .. 8 * 8)
        pixels[i * 4 .. i * 4 + 4] = [cast(ubyte)(i * 3), 195, 120, 255];
    MeshData mesh;
    mesh.vertices = [vec2(-44, -36), vec2(44, -36), vec2(44, 36), vec2(-44, 36)];
    mesh.uvs = [vec2(0, 0), vec2(1, 0), vec2(1, 1), vec2(0, 1)];
    mesh.indices = [0, 1, 2, 0, 2, 3];
    auto puppet = new Puppet();
    auto part = new Part(mesh, [new Texture(pixels[], 8, 8)], puppet.root);
    part.name = "P10";
    puppet.rescanNodes();
    puppet.update();
    return puppet;
}

private ubyte[] readImage(GLuint texture, int w, int h) {
    GLint oldTexture;
    glGetIntegerv(GL_TEXTURE_BINDING_2D, &oldTexture);
    scope(exit) glBindTexture(GL_TEXTURE_2D, oldTexture);
    auto pixels = new ubyte[w * h * 4];
    glBindTexture(GL_TEXTURE_2D, texture);
    glGetTexImage(GL_TEXTURE_2D, 0, GL_RGBA, GL_UNSIGNED_BYTE, pixels.ptr);
    return pixels;
}

private size_t opaquePixels(const(ubyte)[] pixels) {
    size_t count;
    for (size_t i = 3; i < pixels.length; i += 4)
        if (pixels[i] == 255) count++;
    return count;
}

private size_t changedPixels(const(ubyte)[] a, const(ubyte)[] b) {
    size_t count;
    for (size_t i = 0; i < a.length; i += 4)
        if (a[i .. i + 4] != b[i .. i + 4]) count++;
    return count;
}

private GLenum[] glErrors() {
    GLenum[] errors;
    for (auto code = glGetError(); code != GL_NO_ERROR; code = glGetError()) errors ~= code;
    return errors;
}

private struct GlState {
    ReferenceDrawState draw;
    GLint readTarget, depthBuffer, arrayBuffer, unpackBuffer, texture, activeTexture;
    GLfloat[4] clearColor;
    GLboolean[4] colorMask1;
    GLboolean blend1;

    static GlState capture() {
        GlState state;
        state.draw = ReferenceDrawState.capture();
        glGetIntegerv(GL_READ_FRAMEBUFFER_BINDING, &state.readTarget);
        glGetIntegerv(GL_RENDERBUFFER_BINDING, &state.depthBuffer);
        glGetIntegerv(GL_ARRAY_BUFFER_BINDING, &state.arrayBuffer);
        glGetIntegerv(GL_PIXEL_UNPACK_BUFFER_BINDING, &state.unpackBuffer);
        glGetIntegerv(GL_TEXTURE_BINDING_2D, &state.texture);
        glGetIntegerv(GL_ACTIVE_TEXTURE, &state.activeTexture);
        glGetFloatv(GL_COLOR_CLEAR_VALUE, state.clearColor.ptr);
        glGetBooleani_v(GL_COLOR_WRITEMASK, 1, state.colorMask1.ptr);
        state.blend1 = glIsEnabledi(GL_BLEND, 1);
        return state;
    }
}

private void writePreview(string path, const(ubyte)[] pixels, int w, int h) {
    auto ppm = cast(ubyte[])format("P6\n%s %s\n255\n", w, h).dup;
    const ubyte[3] background = [27, 30, 42];
    foreach_reverse (y; 0 .. h) {
        foreach (x; 0 .. w) {
            const i = (y * w + x) * 4;
            ppm ~= pixels[i + 3] ? pixels[i .. i + 3] : background[];
        }
    }
    write(path, ppm);
}

private JSONValue[string] testPreview(ReferenceRenderer renderer, string previewPath) {
    auto renderImage(ReferencePose pose, ReferenceProjection projection) {
        const state = GlState.capture();
        auto texture = renderer.render(pose, projection, size3D[0], size3D[1]);
        enforce(GlState.capture() == state && glErrors().length == 0, "estado GL ao renderizar o 3D");
        return readImage(texture, size3D[0], size3D[1]);
    }
    auto front = renderImage(ReferencePose.init, orthographic);
    const opaque = opaquePixels(front);
    enforce(opaque > 2500 && opaque < size3D[0] * size3D[1] - 2500, "manequim com fundo transparente");
    JSONValue[string] axes;
    foreach (i, pose; [ReferencePose(30, 0, 0), ReferencePose(0, 30, 0), ReferencePose(0, 0, 30)]) {
        const changed = changedPixels(front, renderImage(pose, orthographic));
        enforce(changed > 500, "a rotação precisa modificar o manequim");
        axes[["Y", "X", "Z"][i]] = JSONValue(changed);
    }
    const changedProjection = changedPixels(front, renderImage(ReferencePose.init, perspective));
    enforce(changedProjection > 500, "a perspectiva precisa modificar o manequim");
    if (previewPath.length) writePreview(previewPath, front, size3D[0], size3D[1]);
    return [
        "vertices": JSONValue(referenceBust().length),
        "opaque_pixels_3d": JSONValue(opaque),
        "rotation_changed_pixels": JSONValue(axes),
        "projection_changed_pixels": JSONValue(changedProjection),
    ];
}

private JSONValue testNative(string previewPath) {
    inInit(() => 0.0);
    inSetViewport(size2D[0], size2D[1]);
    inSetClearColor(0, 0, 0, 0);
    auto puppet = syntheticPuppet();
    const sdkInitErrors = glErrors();

    inBeginScene();
    puppet.draw();
    auto baseline = readImage(inGetRenderImage(), size2D[0], size2D[1]);
    enforce(opaquePixels(baseline) > 100, "nenhum personagem 2D visível no teste");
    const sdkDrawErrors = glErrors();
    inEndScene();
    const sdkEndErrors = glErrors();

    const before = GlState.capture();
    auto renderer = new ReferenceRenderer();
    scope(exit) renderer.close();
    enforce(GlState.capture() == before && glErrors().length == 0, "estado GL após preparar a geometria 3D");
    auto result = testPreview(renderer, previewPath);

    GLuint pbo;
    glGenBuffers(1, &pbo);
    scope(exit) glDeleteBuffers(1, &pbo);
    double[] times;
    uint lastTexture, resizes;
    foreach (i; 0 .. 96) {
        inBeginScene();
        enforce(glErrors() == sdkDrawErrors, "OpenGL no Inochi2D antes do 3D");
        const state = GlState.capture();
        if (i % 3 == 0) glBindFramebuffer(GL_READ_FRAMEBUFFER, inGetFramebuffer());
        glViewport(3, 5, size2D[0], size2D[1]);
        glColorMaski(0, GL_FALSE, GL_TRUE, GL_FALSE, GL_TRUE);
        glColorMaski(1, GL_TRUE, GL_FALSE, GL_TRUE, GL_FALSE);
        glEnable(GL_SCISSOR_TEST);
        glEnable(GL_STENCIL_TEST);
        glEnable(GL_CULL_FACE);
        glDepthFunc(GL_GREATER);
        glDepthMask(GL_FALSE);
        glActiveTexture(GL_TEXTURE2);
        glBindTexture(GL_TEXTURE_2D, inGetRenderImage());
        glBindBuffer(GL_PIXEL_UNPACK_BUFFER, pbo);
        const dirty = GlState.capture();
        const w = 192 + 64 * ((i / 8) % 3), h = 128 + 32 * ((i / 8) % 2);
        StopWatch clock;
        clock.start();
        const currentTexture = renderer.render(ReferencePose(i % 90, i % 35, -i % 40),
                                                i % 2 ? orthographic : perspective, w, h);
        glFinish();
        times ~= clock.peek.total!"usecs" / 1000.0;
        if (lastTexture && currentTexture != lastTexture) {
            enforce(glIsTexture(lastTexture) == GL_FALSE, "textura anterior após redimensionar");
            resizes++;
        }
        lastTexture = currentTexture;
        enforce(GlState.capture() == dirty && !glErrors().length, "estado GL compartilhado não foi restaurado");
        glBindBuffer(GL_PIXEL_UNPACK_BUFFER, state.unpackBuffer);
        glBindTexture(GL_TEXTURE_2D, 0);
        glActiveTexture(state.activeTexture);
        glBindFramebuffer(GL_READ_FRAMEBUFFER, state.readTarget);
        glColorMaski(1, state.colorMask1[0], state.colorMask1[1], state.colorMask1[2], state.colorMask1[3]);
        state.draw.restore();
        puppet.draw();
        enforce(readImage(inGetRenderImage(), size2D[0], size2D[1]) == baseline, "pixels 2D divergiram após o 3D");
        enforce(!glErrors().length, "erro GL ao desenhar 2D após 3D");
        inEndScene();
        enforce(glErrors() == sdkEndErrors, "erro GL novo no final da cena 2D");
    }
    enforce(resizes == 11, "redimensionamentos insuficientes");
    bool rejected;
    try renderer.render(ReferencePose.init, orthographic, 1025, 128);
    catch (Exception) rejected = true;
    enforce(rejected && glIsTexture(lastTexture) == GL_TRUE, "dimensão inválida precisa preservar a textura");
    renderer.close();
    enforce(glIsTexture(lastTexture) == GL_FALSE && !glErrors().length, "limpeza de texturas da referência");
    sort(times);
    result["opaque_pixels_2d"] = JSONValue(opaquePixels(baseline));
    result["rgba_2d_sha256"] = JSONValue(toHexString!(LetterCase.lower)(sha256Of(baseline)).idup);
    result["frames_with_same_2d"] = JSONValue(times.length);
    result["resizes_after_first_frame"] = JSONValue(resizes);
    result["p50_ms_including_gl_finish"] = JSONValue(times[times.length / 2 - 1]);
    result["p95_ms_including_gl_finish"] = JSONValue(times[(times.length * 95 + 99) / 100 - 1]);
    result["gl_errors_sdk_init"] = JSONValue(sdkInitErrors);
    result["gl_errors_sdk_draw"] = JSONValue(sdkDrawErrors);
    result["gl_errors_sdk_end"] = JSONValue(sdkEndErrors);
    return JSONValue(result);
}

private JSONValue testCandidates(string path, GlLoader loader) {
    alias AbiVersion = extern (C) uint function();
    alias RaylibDraw = extern (C) int function(GlLoader, uint*);
    alias GltfParse = extern (C) int function(uint*);
    auto lib = load(path.toStringz);
    enforce(lib != invalidHandle, "módulo dos candidatos indisponível");
    scope(exit) unload(lib);
    AbiVersion versionFn;
    RaylibDraw drawFn;
    GltfParse parseFn;
    bindSymbol(lib, cast(void**)&versionFn, "p10_abi_version");
    bindSymbol(lib, cast(void**)&drawFn, "p10_raylib_triangle");
    bindSymbol(lib, cast(void**)&parseFn, "p10_gltf_triangle");
    enforce(versionFn && drawFn && parseFn && versionFn() == 1, "ABI P10 incompatível");
    uint vertices;
    enforce(parseFn(&vertices) == 0 && vertices == 3, "fastgltf não decodificou o triângulo");
    GLint major, minor;
    glGetIntegerv(GL_MAJOR_VERSION, &major);
    glGetIntegerv(GL_MINOR_VERSION, &minor);
    JSONValue[string] result = ["fastgltf_vertices_decoded": JSONValue(vertices)];
    if (major > 3 || (major == 3 && minor >= 3)) {
        glViewport(5, 7, 41, 53);
        glDisablei(GL_BLEND, 0);
        const before = GlState.capture();
        uint opaque;
        const status = drawFn(loader, &opaque);
        enforce(status == 0 && opaque > 100 && opaque < 64 * 64,
                format("Raylib sem triângulo isolado: código %s, pixels %s", status, opaque));
        result["raylib_opaque_pixels"] = JSONValue(opaque);
        result["raylib_preserved_host_state"] = JSONValue(GlState.capture() == before);
        result["raylib_gl_errors"] = JSONValue(glErrors());
    } else {
        result["raylib_skip"] = JSONValue("perfil exigido pelo candidato: OpenGL 3.3");
    }
    return JSONValue(result);
}

void main(string[] args) {
    enforce(args.length >= 2 && args.length <= 3,
            "uso: p10_viewport CAMINHO_CANDIDATOS|--somente-3d [PREVIA.ppm]");
    checkProjection();
    auto loader = openContext();
    scope(exit) closeContext();
    auto renderer = glGetString(GL_RENDERER).fromStringz.idup;
    auto versionName = glGetString(GL_VERSION).fromStringz.idup;
    JSONValue[string] result = ["renderer": JSONValue(renderer), "opengl": JSONValue(versionName)];
    const previewPath = args.length == 3 ? args[2] : "";
    if (args[1] == "--somente-3d") {
        auto previewRenderer = new ReferenceRenderer();
        scope(exit) previewRenderer.close();
        result["native"] = JSONValue(testPreview(previewRenderer, previewPath));
    } else {
        result["native"] = testNative(previewPath);
        result["candidates"] = testCandidates(args[1], loader);
    }
    writeln(JSONValue(result).toString);
}
