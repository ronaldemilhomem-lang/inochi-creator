/*
    Copyright © 2026, InochiVTuber contributors
    Distributed under the 2-Clause BSD License, see LICENSE file.
    SPDX-License-Identifier: BSD-2-Clause

    Executável de teste da P03. Modo estático: biblioteca ligada. Modo dinâmico: testes de
    carregamento e depois a mesma suíte sobre a DLL/.so carregada pela pasta do executável.
    Grava relatório JSON (--relatorio) e sai com 0 somente se tudo passar.
*/
module app;

import core.stdc.stdint;
import std.algorithm : map, sort;
import std.array : array;
import std.datetime.stopwatch : AutoStart, StopWatch;
import std.digest : toHexString;
import std.digest.sha : sha256Of;
import std.file : write;
import std.format : format;
import std.getopt : getopt;
import std.json : JSONValue;
import std.math : ceil;
import std.stdio : writefln, writeln;

import ivt.piloto;
import tests;

static if (dynamicBinding)
    import ivt.piloto.loader;

struct Observation {
    string id;
    string description;
    string result;
}

int main(string[] args) {
    string reportPath, moduleName, v2Name, incompleteName, absolutePath;
    string environment = "não informado";
    bool measure;
    getopt(args, "relatorio", &reportPath, "modulo", &moduleName, "variante-v2", &v2Name,
            "variante-incompleta", &incompleteName, "caminho-absoluto", &absolutePath, "medir", &measure,
            "ambiente", &environment);

    TestResult[] results;
    Observation[] observations;
    string fatal;

    static if (dynamicBinding) {
        results ~= loaderTests(moduleName, v2Name, incompleteName, absolutePath, observations);
        auto library = NativeLibrary.openFromAppDir(moduleName);
        if (!library.loaded)
            fatal = "módulo principal não carregou: " ~ library.error;
        else {
            const bound = bindAll(&library.symbol);
            if (bound.status != BindStatus.ok)
                fatal = format("ligação do módulo principal falhou: %s %s", bound.status, bound.missing);
        }
    }

    JSONValue measurements;
    string digest;
    if (!fatal.length) {
        results ~= runCoreTests();
        digest = computeDigest();
        if (measure)
            measurements = measureCalls(environment);
    }

    const failed = results.length - results.map!(r => r.passed).countTrue;
    const ok = !fatal.length && failed == 0;
    foreach (r; results)
        writefln("%s %-28s %s %8.2f ms %s", r.id, r.name, r.passed ? "aprovado " : "REPROVADO",
                r.milliseconds, r.detail);
    foreach (o; observations)
        writefln("%s %-28s observação: %s", o.id, o.description, o.result);
    if (fatal.length)
        writeln("FATAL: ", fatal);
    writefln("modo %s: %s aprovados, %s reprovados; digest %s", dynamicBinding ? "dinamico" : "estatico",
            results.length - failed, failed, digest);

    if (reportPath.length) {
        JSONValue report = [
            "schema_version": JSONValue(1),
            "modo": JSONValue(dynamicBinding ? "dinamico" : "estatico"),
            "plataforma": JSONValue(platformName()),
            "compilador_d": JSONValue(format("%s %s", __VENDOR__, __VERSION__)),
            "abi_versao": JSONValue(fatal.length ? "" : format("%s.%s",
                    ivtVersionMajor(ivt_piloto_abi_version()), ivtVersionMinor(ivt_piloto_abi_version()))),
            "testes": JSONValue(results.map!(r => JSONValue([
                "id": JSONValue(r.id), "nome": JSONValue(r.name),
                "resultado": JSONValue(r.passed ? "aprovado" : "reprovado"),
                "detalhe": JSONValue(r.detail), "ms": JSONValue(r.milliseconds)
            ])).array),
            "observacoes": JSONValue(observations.map!(o => JSONValue([
                "id": JSONValue(o.id), "descricao": JSONValue(o.description), "resultado": JSONValue(o.result)
            ])).array),
            "concorrencia_mesmo_handle": JSONValue(concurrencyNote),
            "digest_sha256": JSONValue(digest),
            "medicoes": measurements,
            "fatal": JSONValue(fatal),
            "aprovados": JSONValue(results.length - failed),
            "reprovados": JSONValue(failed),
            "resultado": JSONValue(ok ? "aprovado" : "reprovado"),
        ];
        write(reportPath, report.toPrettyString ~ "\n");
    }
    return ok ? 0 : 1;
}

size_t countTrue(R)(R range) {
    size_t total;
    foreach (value; range)
        total += value ? 1 : 0;
    return total;
}

string platformName() {
    version (Windows)
        return "windows-x86_64";
    else version (linux)
        return "linux-x86_64";
    else
        return "outra";
}

/// Saída de referência para comparar modos e plataformas (mesma entrada, mesmas operações).
string computeDigest() {
    auto handle = newHandle();
    scope (exit)
        ivt_piloto_destroy(handle);
    auto polygon = randomPolygon(2026, 64);
    ivt_piloto_buffer* buffer;
    if (ivt_piloto_subdivide(handle, polygon.ptr, 64, 6, null, null, &buffer) != IVT_OK)
        return "falha";
    scope (exit)
        ivt_piloto_buffer_free(buffer);
    const count = ivt_piloto_buffer_count(buffer);
    const float[6] matrix = [0.8f, 0.6f, -0.6f, 0.8f, 12.5f, -3.25f];
    auto output = new float[cast(size_t)(2 * count)];
    if (ivt_piloto_transform(handle, ivt_piloto_buffer_data(buffer), count, matrix.ptr, output.ptr, count) != IVT_OK)
        return "falha";
    return toHexString(sha256Of(cast(const(ubyte)[]) output)).idup;
}

double percentile(double[] values, double p) {
    auto sorted = values.dup;
    sort(sorted);
    const rank = cast(size_t) ceil(p / 100.0 * sorted.length);
    return sorted[rank == 0 ? 0 : rank - 1];
}

JSONValue summary(double[] values, string unit) {
    return JSONValue([
        "unidade": JSONValue(unit), "amostras": JSONValue(values.length),
        "p50": JSONValue(percentile(values, 50)), "p95": JSONValue(percentile(values, 95))
    ]);
}

__gshared uint64_t sink;

/// Diagnóstico: percentis nearest-rank como na Q01, aquecimento descartado; sem as 3 repetições do método.
JSONValue measureCalls(string environment) {
    double[] callNs, transformUs, subdivideUs, pairNs;
    auto handle = newHandle();
    scope (exit)
        ivt_piloto_destroy(handle);

    foreach (round; 0 .. 220) {
        auto watch = StopWatch(AutoStart.yes);
        foreach (_; 0 .. 10_000)
            sink += ivt_piloto_abi_version();
        if (round >= 20)
            callNs ~= watch.peek.total!"nsecs" / 10_000.0;
    }

    auto polygon = randomPolygon(77, 4096);
    auto output = new float[polygon.length];
    const float[6] matrix = [0.8f, 0.6f, -0.6f, 0.8f, 1, 2];
    foreach (round; 0 .. 320) {
        auto watch = StopWatch(AutoStart.yes);
        ivt_piloto_transform(handle, polygon.ptr, 4096, matrix.ptr, output.ptr, 4096);
        if (round >= 20)
            transformUs ~= watch.peek.total!"nsecs" / 1000.0;
    }

    auto small = randomPolygon(78, 64);
    foreach (round; 0 .. 120) {
        auto watch = StopWatch(AutoStart.yes);
        ivt_piloto_buffer* buffer;
        ivt_piloto_subdivide(handle, small.ptr, 64, 8, null, null, &buffer);
        ivt_piloto_buffer_free(buffer);
        if (round >= 20)
            subdivideUs ~= watch.peek.total!"nsecs" / 1000.0;
    }

    foreach (round; 0 .. 220) {
        auto watch = StopWatch(AutoStart.yes);
        foreach (_; 0 .. 1000) {
            ivt_piloto* h;
            ivt_piloto_create(null, &h);
            ivt_piloto_destroy(h);
        }
        if (round >= 20)
            pairNs ~= watch.peek.total!"nsecs" / 1000.0;
    }
    return JSONValue([
        "ambiente": JSONValue(environment),
        "nota": JSONValue("medição de diagnóstico; não é hardware de referência da Q01"),
        "chamada_trivial_abi_version": summary(callNs, "ns/chamada"),
        "transform_4096_vertices": summary(transformUs, "us/operação"),
        "subdivide_64x2^8_com_free": summary(subdivideUs, "us/operação"),
        "create_destroy": summary(pairNs, "ns/par"),
    ]);
}

static if (dynamicBinding)
TestResult[] loaderTests(string moduleName, string v2Name, string incompleteName, string absolutePath,
        ref Observation[] observations) {
    TestResult[] results;

    results ~= runTest("L01", "modulo_ausente_fallback", delegate() {
        version (Windows)
            enum missingName = "ivt_piloto_inexistente.dll";
        else
            enum missingName = "libivt_piloto_inexistente.so";
        auto native = NativeLibrary.openFromAppDir(missingName);
        expect(!native.loaded && native.error.length > 0, "carregador próprio: ausência não detectada");
        auto bindbc = BindbcLibrary.open(missingName);
        expect(!bindbc.loaded && bindbc.error.length > 0, "bindbc-loader: ausência não detectada");
        expect(!anyBound(), "ponteiros ligados sem módulo");
    });

    results ~= runTest("L02", "versao_maior_incompativel", delegate() {
        expect(v2Name.length > 0, "--variante-v2 ausente");
        auto library = NativeLibrary.openFromAppDir(v2Name);
        expect(library.loaded, "variante v2 não carregou: " ~ library.error);
        scope (exit)
            library.close();
        const bound = bindAll(&library.symbol);
        expect(bound.status == BindStatus.versionMismatch, format("estado %s", bound.status));
        expect(ivtVersionMajor(bound.foundVersion) == 2, format("versão lida %08x", bound.foundVersion));
        expect(!anyBound(), "funções ligadas apesar da versão incompatível");
    });

    results ~= runTest("L03", "simbolo_ausente", delegate() {
        expect(incompleteName.length > 0, "--variante-incompleta ausente");
        auto library = NativeLibrary.openFromAppDir(incompleteName);
        expect(library.loaded, "variante incompleta não carregou: " ~ library.error);
        scope (exit)
            library.close();
        const bound = bindAll(&library.symbol);
        expect(bound.status == BindStatus.missingSymbol, format("estado %s", bound.status));
        expect(bound.missing == ["ivt_piloto_cancel"], format("faltando %s", bound.missing));
        expect(!anyBound(), "ligação parcial ficou ativa");
    });

    results ~= runTest("L04", "bindbc_nome_simples_pasta_unicode", delegate() {
        auto library = BindbcLibrary.open(moduleName);
        expect(library.loaded, "bindbc-loader não carregou pelo nome: " ~ library.error);
        scope (exit)
            library.close();
        const bound = bindAll(&library.symbol);
        expect(bound.status == BindStatus.ok, format("ligação %s %s", bound.status, bound.missing));
        expect(abiCompatible(ivt_piloto_abi_version()), "versão após ligar");
        unbindAll();
    });

    results ~= runTest("L05", "nativo_caminho_absoluto_unicode", delegate() {
        expect(absolutePath.length > 0, "--caminho-absoluto ausente");
        auto library = NativeLibrary.openPath(absolutePath);
        expect(library.loaded, "carregador próprio falhou: " ~ library.error);
        scope (exit)
            library.close();
        const bound = bindAll(&library.symbol);
        expect(bound.status == BindStatus.ok, format("ligação %s %s", bound.status, bound.missing));
        ivt_piloto* handle;
        expectStatus(ivt_piloto_create(null, &handle), IVT_OK, "create pelo caminho Unicode");
        ivt_piloto_destroy(handle);
        unbindAll();
    });

    // Não é critério de aprovação: registra o comportamento do bindbc-loader 1.0.3
    // (LoadLibraryA) com caminho absoluto fora da página de código ANSI.
    if (absolutePath.length) {
        auto library = BindbcLibrary.open(absolutePath);
        observations ~= Observation("O01", "bindbc_caminho_absoluto_unicode",
                library.loaded ? "carregou" : "não carregou: " ~ library.error);
        if (library.loaded)
            library.close();
    }
    return results;
}
