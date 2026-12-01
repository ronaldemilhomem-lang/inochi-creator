/*
    Copyright © 2026, InochiVTuber contributors
    Distributed under the 2-Clause BSD License, see LICENSE file.
    SPDX-License-Identifier: BSD-2-Clause

    Ligação crua com a ABI C do piloto. Com `version(IvtPilotoEstatico)` as funções vêm da
    biblioteca estática; caso contrário são ponteiros preenchidos por bindAll a partir de
    um resolvedor de símbolos (carregador próprio ou bindbc-loader).
*/
module ivt.piloto.c;

public import ivt.piloto.types;
import core.stdc.stdint : uint32_t;
static import ivt.piloto.prototypes;

/// Nomes das funções da ABI, derivados dos protótipos (fonte única).
enum string[] functionNames = () {
    string[] names;
    foreach (member; __traits(allMembers, ivt.piloto.prototypes)) {
        if (member.length > 11 && member[0 .. 11] == "ivt_piloto_")
            names ~= member;
    }
    return names;
}();

static assert(functionNames.length == 14, "lista de funções da ABI mudou: revisar contrato");
static assert(functionNames[0] == "ivt_piloto_abi_version");

version (IvtPilotoEstatico) {
    public import ivt.piloto.prototypes;

    enum bool dynamicBinding = false;
} else {
    enum bool dynamicBinding = true;

    static foreach (name; functionNames)
        mixin("__gshared typeof(&ivt.piloto.prototypes." ~ name ~ ") " ~ name ~ ";");

    enum BindStatus {
        ok,
        missingSymbol,
        versionMismatch,
    }

    struct BindResult {
        BindStatus status;
        uint32_t foundVersion;
        string[] missing;
    }

    /**
        Liga todas as funções. A versão é lida primeiro, pela única assinatura congelada;
        com maior incompatível nada mais é resolvido nem chamado. Em qualquer falha os
        ponteiros ficam nulos. Chamar antes de criar threads que usem o módulo.
    */
    BindResult bindAll(scope void* delegate(const(char)* symbol) nothrow resolve) nothrow {
        unbindAll();
        auto versionFn = cast(typeof(&ivt.piloto.prototypes.ivt_piloto_abi_version))
            resolve("ivt_piloto_abi_version");
        if (versionFn is null)
            return BindResult(BindStatus.missingSymbol, 0, ["ivt_piloto_abi_version"]);
        const found = versionFn();
        if (!abiCompatible(found))
            return BindResult(BindStatus.versionMismatch, found, null);

        string[] missing;
        static foreach (name; functionNames) {{
            void* address = resolve((name ~ "\0").ptr);
            if (address is null)
                missing ~= name;
            else
                mixin(name) = cast(typeof(mixin(name))) address;
        }}
        if (missing.length) {
            unbindAll();
            return BindResult(BindStatus.missingSymbol, found, missing);
        }
        return BindResult(BindStatus.ok, found, null);
    }

    void unbindAll() nothrow @nogc {
        static foreach (name; functionNames)
            mixin(name) = null;
    }

    bool anyBound() nothrow @nogc {
        static foreach (name; functionNames)
            if (mixin(name) !is null)
                return true;
        return false;
    }
}
