// SPDX-License-Identifier: BSD-2-Clause
// Test-only WGL adaptation of tools/hardware_profile.py (same repository).
// Linux reuses the existing Q02 EGL host. No windowing/runtime dependency added.
module visual_context;
import bindbc.opengl;
import std.exception : enforce;
import std.string : fromStringz, toStringz;

version (linux) {
    import contexto_gl : criaContextoGl;
    string createContext() { return criaContextoGl(); }
    void destroyContext() {} // Existing EGL helper is process-scoped.
} else version (Windows) {
    import core.sys.windows.windows;
    private HWND window;
    private HDC dc;
    private HGLRC context;
    private HMODULE library;
    private alias Create = extern(Windows) HGLRC function(HDC);
    private alias Current = extern(Windows) BOOL function(HDC, HGLRC);
    private alias Delete = extern(Windows) BOOL function(HGLRC);
    private Current makeCurrent;
    private Delete deleteContext;
    string createContext() {
        library = LoadLibraryA("opengl32.dll");
        enforce(library !is null, "opengl32.dll unavailable");
        auto create = cast(Create)GetProcAddress(library, "wglCreateContext");
        makeCurrent = cast(Current)GetProcAddress(library, "wglMakeCurrent");
        deleteContext = cast(Delete)GetProcAddress(library, "wglDeleteContext");
        enforce(create !is null && makeCurrent !is null && deleteContext !is null, "WGL entries unavailable");
        window = CreateWindowExA(0, "STATIC", "P05 isolated SDK test", 0, 0, 0, 1, 1,
                                null, null, null, null);
        enforce(window !is null, "CreateWindowEx failed");
        dc = GetDC(window);
        enforce(dc !is null, "GetDC failed");
        PIXELFORMATDESCRIPTOR pfd;
        pfd.nSize = PIXELFORMATDESCRIPTOR.sizeof;
        pfd.nVersion = 1;
        pfd.dwFlags = PFD_DRAW_TO_WINDOW | PFD_SUPPORT_OPENGL | PFD_DOUBLEBUFFER;
        pfd.cColorBits = 32;
        pfd.cDepthBits = 24;
        auto format = ChoosePixelFormat(dc, &pfd);
        enforce(format > 0 && SetPixelFormat(dc, format, &pfd), "pixel format unavailable");
        context = create(dc);
        enforce(context !is null && makeCurrent(dc, context), "WGL context failed");
        enforce(loadOpenGL() >= GLSupport.gl32, "OpenGL 3.2 unavailable");
        return cast(string)glGetString(GL_RENDERER).fromStringz.idup ~ " | "
            ~ cast(string)glGetString(GL_VERSION).fromStringz.idup;
    }
    void destroyContext() {
        unloadOpenGL();
        if (makeCurrent !is null) makeCurrent(null, null);
        if (context !is null && deleteContext !is null) deleteContext(context);
        if (dc !is null) ReleaseDC(window, dc);
        if (window !is null) DestroyWindow(window);
        if (library !is null) FreeLibrary(library);
    }
} else {
    static assert(false, "P05 visual test supports Linux/EGL and Windows/WGL only");
}
