/**
Q13: registro de queda do editor de automação (só Windows, só testes).

No notebook do dono o editor caiu com 0xC0000005 no endereço 0 (chamada por um ponteiro de função
nulo) depois de 53 min, sem nenhuma linha de saída e sem crash dump: o Windows só registra
"módulo unknown, deslocamento 0", o que não diz quem chamou.

`instalarFalha(dir)` põe um filtro de exceção não tratada no processo. Na queda ele grava, antes
de o Windows fechar o programa:
- `falha.txt`: código, endereço, linha (thread) que caiu e se é a principal, e os endereços de
  retorno achados no topo da pilha, cada um como módulo+deslocamento e, se houver .pdb ao lado do
  executável, com o nome da função (dbghelp);
- `falha.dmp`: um minidump (pilhas e módulos de todas as linhas, sem a memória do processo, por
  isso sem imagens nem dados do usuário).
Depois devolve EXCEPTION_CONTINUE_SEARCH: o Windows segue fazendo o registro dele.

Com endereço 0 o processador já saltou: o endereço de retorno no topo da pilha (Rsp) é quem fez a
chamada. Por isso a varredura da pilha começa exatamente em Rsp.

SPDX-License-Identifier: BSD-2-Clause
*/
module ivt_falha;

version (Windows):

import core.sys.windows.windows;
import core.stdc.stdio : snprintf;

private __gshared {
    wchar[520] arqTexto, arqDump;
    DWORD linhaPrincipal;
    bool instalado;
}

extern (Windows) nothrow @nogc {
    alias FnMiniDump = BOOL function(HANDLE, DWORD, HANDLE, int, void*, void*, void*);
    alias FnSymInit = BOOL function(HANDLE, const(char)*, BOOL);
    alias FnSymFromAddr = BOOL function(HANDLE, ulong, ulong*, void*);
    alias FnSymOpt = DWORD function(DWORD);
}

private struct InfoExcecaoMini {   // MINIDUMP_EXCEPTION_INFORMATION
    align(4):
    DWORD threadId;
    EXCEPTION_POINTERS* ponteiros;
    BOOL ponteirosDoCliente;
}

/// Liga o registro de queda; `dir` é a pasta onde ficam falha.txt e falha.dmp.
void instalarFalha(string dir) {
    import std.utf : toUTF16;
    if (instalado || dir.length == 0) return;
    auto t = toUTF16(dir ~ "\\falha.txt"), d = toUTF16(dir ~ "\\falha.dmp");
    if (t.length >= arqTexto.length || d.length >= arqDump.length) return;
    arqTexto[0 .. t.length] = t[];
    arqTexto[t.length] = 0;
    arqDump[0 .. d.length] = d[];
    arqDump[d.length] = 0;
    linhaPrincipal = GetCurrentThreadId();
    SetUnhandledExceptionFilter(&filtro);
    instalado = true;
}

private extern (Windows) LONG filtro(EXCEPTION_POINTERS* ep) nothrow @nogc {
    __gshared char[16384] buf;
    size_t n;
    void escreve(const(char)* fmt, ulong a = 0, ulong b = 0, ulong c = 0) nothrow @nogc {
        if (n >= buf.length - 1) return;
        int k = snprintf(buf.ptr + n, buf.length - n, fmt, a, b, c);
        if (k > 0) n += k < buf.length - n ? k : buf.length - n - 1;
    }
    auto rec = ep.ExceptionRecord;
    auto ctx = ep.ContextRecord;
    DWORD linha = GetCurrentThreadId();
    escreve("codigo=0x%08llx endereco=0x%016llx\n", rec.ExceptionCode, cast(ulong) rec.ExceptionAddress);
    if (rec.ExceptionCode == EXCEPTION_ACCESS_VIOLATION && rec.NumberParameters >= 2)
        escreve("acesso=%llu (0 leitura, 1 escrita, 8 executar) em 0x%016llx\n",
                rec.ExceptionInformation[0], rec.ExceptionInformation[1]);
    escreve("linha=%llu principal=%llu\n", linha, linhaPrincipal);
    version (X86_64) {
        escreve("rip=0x%016llx rsp=0x%016llx\n", ctx.Rip, ctx.Rsp);
        ulong rsp = ctx.Rsp;
    } else {
        ulong rsp = 0;
    }

    // dbghelp: nomes de função se houver .pdb ao lado do executável (pode faltar: segue sem nomes)
    HANDLE proc = GetCurrentProcess();
    HMODULE dbg = LoadLibraryA("dbghelp.dll");
    FnSymFromAddr symFrom = null;
    if (dbg !is null) {
        auto opt = cast(FnSymOpt) GetProcAddress(dbg, "SymSetOptions");
        auto init = cast(FnSymInit) GetProcAddress(dbg, "SymInitialize");
        if (opt) opt(0x00000002 /*UNDNAME*/ | 0x00000010 /*LOAD_LINES*/ | 0x00000004 /*DEFERRED*/);
        if (init && init(proc, null, TRUE)) symFrom = cast(FnSymFromAddr) GetProcAddress(dbg, "SymFromAddr");
    }

    // varre o topo da pilha: cada valor que cai dentro de um módulo carregado é um provável retorno
    MEMORY_BASIC_INFORMATION mbi;
    size_t achados;
    if (rsp && VirtualQuery(cast(void*) rsp, &mbi, mbi.sizeof)) {
        ulong fim = cast(ulong) mbi.BaseAddress + mbi.RegionSize;
        for (ulong p = rsp; p + 8 <= fim && p < rsp + 8 * 2048 && achados < 40; p += 8) {
            ulong v = *cast(ulong*) p;
            if (v < 0x10000) continue;
            HMODULE m;
            if (!GetModuleHandleExW(0x4 /*FROM_ADDRESS*/ | 0x2 /*UNCHANGED_REFCOUNT*/, cast(LPCWSTR) v, &m)) continue;
            char[260] nome;
            DWORD l = GetModuleFileNameA(m, nome.ptr, nome.length);
            const(char)* curto = nome.ptr;
            foreach (i; 0 .. l) if (nome[i] == '\\') curto = nome.ptr + i + 1;
            escreve("pilha+0x%04llx: ", p - rsp);
            n += snprintf(buf.ptr + n, buf.length - n, "%s+0x%llx", curto, v - cast(ulong) m);
            if (symFrom !is null) {
                // SYMBOL_INFO com 256 caracteres de nome
                __gshared align(8) ubyte[88 + 256] si;
                si[] = 0;
                *cast(uint*) si.ptr = 88;              // SizeOfStruct
                *cast(uint*) (si.ptr + 80) = 255;      // MaxNameLen
                ulong desloc;
                if (symFrom(proc, v, &desloc, si.ptr))
                    n += snprintf(buf.ptr + n, buf.length - n, "  %s+0x%llx", cast(char*) (si.ptr + 84), desloc);
            }
            escreve("\n");
            achados++;
        }
    }

    HANDLE h = CreateFileW(arqTexto.ptr, GENERIC_WRITE, 0, null, CREATE_ALWAYS, FILE_ATTRIBUTE_NORMAL, null);
    if (h != INVALID_HANDLE_VALUE) {
        DWORD w;
        WriteFile(h, buf.ptr, cast(DWORD) n, &w, null);
        CloseHandle(h);
    }
    if (dbg !is null) {
        auto dump = cast(FnMiniDump) GetProcAddress(dbg, "MiniDumpWriteDump");
        HANDLE hd = CreateFileW(arqDump.ptr, GENERIC_WRITE, 0, null, CREATE_ALWAYS, FILE_ATTRIBUTE_NORMAL, null);
        if (dump && hd != INVALID_HANDLE_VALUE) {
            InfoExcecaoMini mei = InfoExcecaoMini(linha, ep, FALSE);
            // MiniDumpNormal | WithThreadInfo | WithUnloadedModules
            dump(proc, GetCurrentProcessId(), hd, 0x0000 | 0x1000 | 0x0020, &mei, null, null);
        }
        if (hd != INVALID_HANDLE_VALUE) CloseHandle(hd);
    }
    return EXCEPTION_CONTINUE_SEARCH;
}
