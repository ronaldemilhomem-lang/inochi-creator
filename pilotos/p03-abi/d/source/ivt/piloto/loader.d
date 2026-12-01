/*
    Copyright © 2026, InochiVTuber contributors
    Distributed under the 2-Clause BSD License, see LICENSE file.
    SPDX-License-Identifier: BSD-2-Clause

    Dois carregadores comparados na P03:
      - NativeLibrary: APIs do sistema com caminho UTF-16 e busca restrita no Windows
        (LoadLibraryExW + LOAD_LIBRARY_SEARCH_*); dlopen de caminho absoluto no POSIX.
      - BindbcLibrary: bindbc-loader 1.0.3 (já fixado em BASE.lock), que usa LoadLibraryA
        com a ordem de busca padrão do Windows.
*/
module ivt.piloto.loader;

version (IvtPilotoEstatico) {
} else:

import std.conv : to;
import std.path : buildPath, dirName;
import std.string : fromStringz, toStringz;

struct NativeLibrary {
    void* handle;
    string error;

    bool loaded() const nothrow @nogc {
        return handle !is null;
    }

    /// Somente a pasta do executável (e System32 para dependências no Windows).
    static NativeLibrary openFromAppDir(string fileName) {
        version (Windows) {
            return openWide(fileName, searchApplicationDir | searchSystem32);
        } else {
            import std.file : thisExePath;

            return openPath(buildPath(dirName(thisExePath()), fileName));
        }
    }

    /// Caminho absoluto, aceita qualquer Unicode (UTF-8 no D, UTF-16 no Windows).
    static NativeLibrary openPath(string absolutePath) {
        version (Windows) {
            return openWide(absolutePath, searchDllLoadDir | searchSystem32);
        } else {
            import core.sys.posix.dlfcn : dlerror, dlopen, RTLD_LOCAL, RTLD_NOW;

            NativeLibrary library;
            library.handle = dlopen(absolutePath.toStringz, RTLD_NOW | RTLD_LOCAL);
            if (library.handle is null) {
                auto message = dlerror();
                library.error = message is null ? "dlopen falhou" : fromStringz(message).idup;
            }
            return library;
        }
    }

    void* symbol(const(char)* name) nothrow @nogc {
        version (Windows) {
            import core.sys.windows.windows : GetProcAddress;

            return cast(void*) GetProcAddress(handle, name);
        } else {
            import core.sys.posix.dlfcn : dlsym;

            return dlsym(handle, name);
        }
    }

    void close() nothrow @nogc {
        if (handle is null)
            return;
        version (Windows) {
            import core.sys.windows.windows : FreeLibrary;

            FreeLibrary(handle);
        } else {
            import core.sys.posix.dlfcn : dlclose;

            dlclose(handle);
        }
        handle = null;
    }

    version (Windows) {
        import core.sys.windows.windows : DWORD;

        // Constantes de libloaderapi.h (Windows 8+, ou 7 com KB2533623).
        enum DWORD searchDllLoadDir = 0x00000100;
        enum DWORD searchApplicationDir = 0x00000200;
        enum DWORD searchSystem32 = 0x00000800;

        private static NativeLibrary openWide(string path, DWORD flags) {
            import core.sys.windows.windows : GetLastError, LoadLibraryExW;
            import std.utf : toUTF16z;

            NativeLibrary library;
            library.handle = cast(void*) LoadLibraryExW(path.toUTF16z, null, flags);
            if (library.handle is null)
                library.error = "LoadLibraryExW falhou, GetLastError=" ~ GetLastError().to!string;
            return library;
        }
    }
}

struct BindbcLibrary {
    import bindbc.loader : SharedLib, invalidHandle;

    SharedLib library;
    string error;

    bool loaded() const nothrow @nogc {
        return library != invalidHandle;
    }

    static BindbcLibrary open(string nameOrPath) {
        import bindbc.loader : errorCount, errors, load, resetErrors;

        resetErrors();
        BindbcLibrary result;
        result.library = load(nameOrPath.toStringz);
        if (!result.loaded) {
            foreach (info; errors()) {
                auto message = info.message;
                result.error ~= fromStringz(info.error).idup ~ ": "
                    ~ (message is null ? "" : fromStringz(message).idup);
            }
        }
        return result;
    }

    void* symbol(const(char)* name) nothrow @nogc {
        import bindbc.loader : bindSymbol;

        void* address;
        bindSymbol(library, &address, name);
        return address;
    }

    void close() nothrow @nogc {
        import bindbc.loader : unload;

        unload(library);
    }
}
