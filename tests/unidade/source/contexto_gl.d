/*
    SPDX-License-Identifier: BSD-2-Clause

    Contexto OpenGL de teste por EGL (pbuffer, sem servidor gráfico), somente Linux.
    Extraído de tests/fixtures/q01/inspect_model.d (PR #2, commit 9f6920e, autoria de
    ronaldemilhomem-lang) para ser reaproveitado pelos testes unitários. Não faz parte do editor.
*/
module contexto_gl;

version (linux):

import bindbc.opengl;
import core.sys.posix.dlfcn;
import std.exception : enforce;
import std.process : environment;
import std.string : fromStringz, toStringz;

private alias Handle = void*;
private alias PlatformDisplay = extern (C) Handle function(uint, Handle, const(void)*);
private alias Initialize = extern (C) uint function(Handle, int*, int*);
private alias BindAPI = extern (C) uint function(uint);
private alias ChooseConfig = extern (C) uint function(Handle, const(int)*, Handle*, int, int*);
private alias CreateSurface = extern (C) Handle function(Handle, Handle, const(int)*);
private alias CreateContext = extern (C) Handle function(Handle, Handle, Handle, const(int)*);
private alias MakeCurrent = extern (C) uint function(Handle, Handle, Handle, Handle);

private T simbolo(T)(Handle lib, string nome) {
    auto fn = cast(T) dlsym(lib, nome.toStringz);
    enforce(fn !is null, "EGL sem a função " ~ nome);
    return fn;
}

/// Cria e ativa um contexto OpenGL 3.2 core; devolve "renderizador | versão".
string criaContextoGl() {
    auto lib = dlopen("libEGL.so.1", RTLD_NOW | RTLD_LOCAL);
    enforce(lib !is null, "libEGL.so.1 indisponível");
    auto display = simbolo!PlatformDisplay(lib, "eglGetPlatformDisplay")(0x31DD, null, null);
    int major, minor;
    enforce(simbolo!Initialize(lib, "eglInitialize")(display, &major, &minor) != 0, "eglInitialize falhou");
    enforce(simbolo!BindAPI(lib, "eglBindAPI")(0x30A2) != 0, "API OpenGL indisponível no EGL");
    int[] configAttrs = [0x3033, 1, 0x3040, 8, 0x3024, 8, 0x3023, 8, 0x3022, 8, 0x3021, 8, 0x3038];
    Handle config;
    int count;
    enforce(simbolo!ChooseConfig(lib, "eglChooseConfig")(display, configAttrs.ptr, &config, 1, &count) != 0
            && count == 1, "sem configuração EGL pbuffer");
    int[] surfaceAttrs = [0x3057, 64, 0x3056, 64, 0x3038];
    auto surface = simbolo!CreateSurface(lib, "eglCreatePbufferSurface")(display, config, surfaceAttrs.ptr);
    enforce(surface !is null, "eglCreatePbufferSurface falhou");
    int[] contextAttrs = [0x3098, 3, 0x30FB, 2, 0x30FD, 1, 0x3038];
    auto context = simbolo!CreateContext(lib, "eglCreateContext")(display, config, null, contextAttrs.ptr);
    enforce(context !is null, "eglCreateContext falhou");
    enforce(simbolo!MakeCurrent(lib, "eglMakeCurrent")(display, surface, surface, context) != 0,
            "eglMakeCurrent falhou");
    // O binding fixado escolhe a rota EGL pelo tipo de sessão; nenhum servidor é usado.
    environment["XDG_SESSION_TYPE"] = "wayland";
    auto suporte = loadOpenGL();
    enforce(suporte >= GLSupport.gl32, "OpenGL 3.2 indisponível no contexto de teste");
    return cast(string) glGetString(GL_RENDERER).fromStringz.idup ~ " | "
        ~ cast(string) glGetString(GL_VERSION).fromStringz.idup;
}
