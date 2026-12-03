/*
    Copyright © 2026, InochiVTuber contributors
    Distributed under the 2-Clause BSD License, see LICENSE file.
    SPDX-License-Identifier: BSD-2-Clause

    Testes de ida e volta da ABI C (P03), comuns aos modos estático e dinâmico.
    Não usam assert (desligado em release): cada verificação lança CheckFailure.
*/
module tests;

import core.atomic : atomicLoad, atomicOp, atomicStore;
import core.memory : GC;
import core.stdc.stdint;
import core.thread : Thread;
import std.algorithm : canFind;
import std.datetime.stopwatch : AutoStart, StopWatch;
import std.format : format;
import std.math : cos, PI, sin;
import std.path : baseName;

import ivt.piloto;

struct TestResult {
    string id;
    string name;
    bool passed;
    string detail;
    double milliseconds;
}

class CheckFailure : Exception {
    this(string message, string file = __FILE__, size_t line = __LINE__) {
        super(message, file, line);
    }
}

void expect(bool condition, lazy string message, string file = __FILE__, size_t line = __LINE__) {
    if (!condition)
        throw new CheckFailure(message, file, line);
}

void expectStatus(ivt_status actual, ivt_status expected, string what,
        string file = __FILE__, size_t line = __LINE__) {
    if (actual != expected)
        throw new CheckFailure(format("%s: esperado %s, obtido %s (%s)", what, statusName(expected),
                statusName(actual), lastErrorMessage()), file, line);
}

TestResult runTest(string id, string name, void delegate() body) {
    auto watch = StopWatch(AutoStart.yes);
    TestResult result = {id: id, name: name};
    try {
        body();
        result.passed = true;
    } catch (Throwable throwable) {
        result.detail = format("%s (%s:%s)", throwable.msg, baseName(throwable.file), throwable.line);
    }
    result.milliseconds = watch.peek.total!"usecs" / 1000.0;
    return result;
}

TestResult runTest(string id, string name, void function() body) {
    import std.functional : toDelegate;

    return runTest(id, name, toDelegate(body));
}

// ---- utilidades -----------------------------------------------------------------------

uint64_t live() nothrow @nogc {
    return ivt_piloto_debug_live_objects();
}

ivt_piloto* newHandle(uint64_t maxVertices = 0) {
    ivt_piloto_config config = {
        struct_size: ivt_piloto_config.sizeof, flags: 0, max_vertices: maxVertices
    };
    ivt_piloto* handle;
    expectStatus(ivt_piloto_create(&config, &handle), IVT_OK, "create");
    expect(handle !is null, "handle nulo após sucesso");
    return handle;
}

/// Pseudoaleatório determinístico (xorshift32), valores em [-100, 100].
float[] randomPolygon(uint seed, size_t count) {
    auto xy = new float[2 * count];
    uint state = seed | 1;
    foreach (ref value; xy) {
        state ^= state << 13;
        state ^= state >> 17;
        state ^= state << 5;
        value = (state % 20_001) / 100.0f - 100.0f;
    }
    return xy;
}

float[] transformReference(const(float)[] xy, const float[6] m) {
    auto result = new float[xy.length];
    for (size_t i = 0; i < xy.length; i += 2) {
        const x = xy[i], y = xy[i + 1];
        result[i] = m[0] * x + m[2] * y + m[4];
        result[i + 1] = m[1] * x + m[3] * y + m[5];
    }
    return result;
}

float[] chaikinReference(const(float)[] xy, uint iterations) {
    auto current = xy.dup;
    foreach (_; 0 .. iterations) {
        const n = current.length / 2;
        auto next = new float[4 * n];
        foreach (i; 0 .. n) {
            const j = (i + 1 == n) ? 0 : i + 1;
            const x0 = current[2 * i], y0 = current[2 * i + 1];
            const x1 = current[2 * j], y1 = current[2 * j + 1];
            next[4 * i + 0] = 0.75f * x0 + 0.25f * x1;
            next[4 * i + 1] = 0.75f * y0 + 0.25f * y1;
            next[4 * i + 2] = 0.25f * x0 + 0.75f * x1;
            next[4 * i + 3] = 0.25f * y0 + 0.75f * y1;
        }
        current = next;
    }
    return current;
}

float maxAbsDifference(const(float)[] a, const(float)[] b) {
    expect(a.length == b.length, format("tamanhos diferentes: %s e %s", a.length, b.length));
    float worst = 0;
    foreach (i; 0 .. a.length) {
        const d = a[i] > b[i] ? a[i] - b[i] : b[i] - a[i];
        if (d > worst)
            worst = d;
    }
    return worst;
}

float[6] invertAffine(const float[6] m) {
    const double a = m[0], b = m[1], c = m[2], d = m[3], tx = m[4], ty = m[5];
    const det = a * d - b * c;
    return [cast(float)(d / det), cast(float)(-b / det), cast(float)(-c / det), cast(float)(a / det),
        cast(float)((c * ty - d * tx) / det), cast(float)((b * tx - a * ty) / det)];
}

float[6] rotationScale(double degrees, double scale, float tx, float ty) {
    const r = degrees * PI / 180.0;
    return [cast(float)(scale * cos(r)), cast(float)(scale * sin(r)), cast(float)(-scale * sin(r)),
        cast(float)(scale * cos(r)), tx, ty];
}

immutable float[8] unitSquare = [0, 0, 1, 0, 1, 1, 0, 1];
immutable float[6] identity = [1, 0, 0, 1, 0, 0];

// ---- callbacks C ----------------------------------------------------------------------

struct CallbackState {
    int calls;
    int cancelAt;
    shared(int)* phase;
    ivt_piloto* handle;
    ivt_status reentrant = -1;
    ivt_status otherThread = -1;
}

extern (C) int32_t countingCallback(void* userData, uint64_t done, uint64_t total) nothrow {
    auto state = cast(CallbackState*) userData;
    ++state.calls;
    return (state.cancelAt != 0 && state.calls >= state.cancelAt) ? IVT_PROGRESS_CANCEL : IVT_PROGRESS_CONTINUE;
}

/// Na 1ª iteração sinaliza outra thread e espera ela chamar ivt_piloto_cancel.
extern (C) int32_t crossThreadCallback(void* userData, uint64_t done, uint64_t total) nothrow {
    auto state = cast(CallbackState*) userData;
    ++state.calls;
    if (state.calls == 1) {
        atomicStore(*state.phase, 1);
        while (atomicLoad(*state.phase) != 2)
            Thread.yield();
    }
    return IVT_PROGRESS_CONTINUE;
}

/// Na 1ª iteração tenta usar o mesmo handle de forma reentrante e a partir de outra thread.
extern (C) int32_t reentrantCallback(void* userData, uint64_t done, uint64_t total) nothrow {
    auto state = cast(CallbackState*) userData;
    ++state.calls;
    if (state.calls == 1) {
        float[2] point = [1, 2];
        float[2] output;
        state.reentrant = ivt_piloto_transform(state.handle, point.ptr, 1, identity.ptr, output.ptr, 1);
        try {
            auto thread = new Thread({
                float[2] p = [3, 4];
                float[2] o;
                state.otherThread = ivt_piloto_transform(state.handle, p.ptr, 1, identity.ptr, o.ptr, 1);
            });
            thread.start();
            thread.join();
        } catch (Throwable) {
            state.otherThread = -2;
        }
    }
    return IVT_PROGRESS_CONTINUE;
}

// ---- casos ----------------------------------------------------------------------------

void testVersion() {
    const found = ivt_piloto_abi_version();
    expect(ivtVersionMajor(found) == IVT_PILOTO_ABI_MAJOR, format("maior %s", ivtVersionMajor(found)));
    expect(ivtVersionMinor(found) >= IVT_PILOTO_ABI_MINOR, format("menor %s", ivtVersionMinor(found)));
    expect(abiCompatible(ivtVersionMake(1, 0)), "1.0 deveria ser compatível");
    expect(abiCompatible(ivtVersionMake(1, 7)), "1.7 (acréscimos) deveria ser compatível");
    expect(!abiCompatible(ivtVersionMake(2, 0)), "2.0 não pode ser aceito");
    expect(!abiCompatible(ivtVersionMake(0, 9)), "0.9 não pode ser aceito");
    expect(!abiCompatible(ivtVersionMake(1, 0), 1, 1), "chamador que exige 1.1 não aceita 1.0");
}

void testCreateDestroy() {
    const base = live();
    ivt_piloto* handle;
    expectStatus(ivt_piloto_create(null, &handle), IVT_OK, "create com config NULL (padrões)");
    expect(live() == base + 1, "handle não contado");
    ivt_piloto_destroy(handle);
    expect(live() == base, "destroy não liberou");
    expectStatus(ivt_piloto_create(null, null), IVT_ERR_INVALID_ARGUMENT, "create sem out_handle");
    ivt_piloto_destroy(null);
    foreach (_; 0 .. 1000)
        ivt_piloto_destroy(newHandle());
    expect(live() == base, format("vazamento após 1000 ciclos: %s objetos", live() - base));
}

void testVersionedConfig() {
    const base = live();
    ivt_piloto_config small = {struct_size: 8};
    auto handle = cast(ivt_piloto*) cast(void*) 1;
    expectStatus(ivt_piloto_create(&small, &handle), IVT_ERR_INVALID_ARGUMENT, "struct_size 8");
    expect(handle is null, "out_handle não foi anulado na falha");
    ivt_piloto_config huge = {struct_size: 5000};
    expectStatus(ivt_piloto_create(&huge, &handle), IVT_ERR_INVALID_ARGUMENT, "struct_size 5000");

    static struct FutureConfig {
        ivt_piloto_config v1;
        uint64_t futureField;
    }

    FutureConfig future = {v1: {struct_size: FutureConfig.sizeof}};
    expectStatus(ivt_piloto_create(&future.v1, &handle), IVT_OK, "chamador mais novo com campo futuro zerado");
    ivt_piloto_destroy(handle);
    future.futureField = 7;
    expectStatus(ivt_piloto_create(&future.v1, &handle), IVT_ERR_UNSUPPORTED, "campo futuro preenchido");

    ivt_piloto_config flags = {struct_size: 16, flags: 1};
    expectStatus(ivt_piloto_create(&flags, &handle), IVT_ERR_UNSUPPORTED, "flags desconhecidas");
    ivt_piloto_config limit = {struct_size: 16, max_vertices: IVT_PILOTO_HARD_MAX_VERTICES + 1};
    expectStatus(ivt_piloto_create(&limit, &handle), IVT_ERR_LIMIT_EXCEEDED, "max_vertices acima de 2^28");

    auto defaults = newHandle(0);
    scope (exit)
        ivt_piloto_destroy(defaults);
    ivt_piloto_buffer* buffer;
    // 3 << 19 = 1.572.864 > 2^20 (padrão); 3 << 18 cabe.
    float[6] triangle = [0, 0, 1, 0, 0, 1];
    expectStatus(ivt_piloto_subdivide(defaults, triangle.ptr, 3, 19, null, null, &buffer),
            IVT_ERR_LIMIT_EXCEEDED, "limite padrão de vértices");
    expectStatus(ivt_piloto_subdivide(defaults, triangle.ptr, 3, 18, null, null, &buffer), IVT_OK,
            "limite padrão, no limite");
    expect(ivt_piloto_buffer_count(buffer) == 3UL << 18, "contagem no limite");
    ivt_piloto_buffer_free(buffer);
    expect(live() == base + 1, "vazamento em configuração");
}

void testUtf8RoundTrip() {
    const base = live();
    auto handle = newHandle();
    scope (exit)
        ivt_piloto_destroy(handle);
    const text = "Midori — coração, ação e 🎭";
    expectStatus(ivt_piloto_set_name(handle, text.ptr, text.length), IVT_OK, "set_name UTF-8");

    uint64_t needed;
    expectStatus(ivt_piloto_get_name(handle, null, 0, &needed), IVT_ERR_BUFFER_TOO_SMALL, "consulta de tamanho");
    expect(needed == text.length + 1, format("needed %s, esperado %s", needed, text.length + 1));
    expect(lastErrorMessage().length > 0, "falha sem mensagem");

    auto sentinel = new char[cast(size_t) needed - 1];
    sentinel[] = '#';
    expectStatus(ivt_piloto_get_name(handle, sentinel.ptr, sentinel.length, &needed),
            IVT_ERR_BUFFER_TOO_SMALL, "buffer um byte menor");
    foreach (c; sentinel)
        expect(c == '#', "buffer insuficiente foi escrito");

    auto exact = new char[cast(size_t) needed];
    expectStatus(ivt_piloto_get_name(handle, exact.ptr, exact.length, &needed), IVT_OK, "buffer exato");
    expect(exact[$ - 1] == '\0', "sem NUL final");
    expect(exact[0 .. $ - 1] == text, "texto voltou diferente");

    static immutable string[] invalid = ["\xC3\x28", "\xC0\xAF", "\xED\xA0\x80", "\xF4\x90\x80\x80", "a\0b", "\xE2\x82"];
    foreach (bad; invalid)
        expectStatus(ivt_piloto_set_name(handle, bad.ptr, bad.length), IVT_ERR_INVALID_ARGUMENT,
                format("UTF-8 inválido %(%02x%)", cast(const(ubyte)[]) bad));
    auto pilot = Pilot.create();
    pilot.name = text;
    expect(pilot.name == text, "wrapper: ida e volta do nome");
    pilot.name = "";
    expect(pilot.name == "", "nome vazio");

    auto boundary = new char[IVT_PILOTO_MAX_NAME_BYTES + 1];
    boundary[] = 'a';
    expectStatus(ivt_piloto_set_name(handle, boundary.ptr, IVT_PILOTO_MAX_NAME_BYTES), IVT_OK, "256 bytes");
    expectStatus(ivt_piloto_set_name(handle, boundary.ptr, boundary.length), IVT_ERR_LIMIT_EXCEEDED, "257 bytes");
    expectStatus(ivt_piloto_set_name(handle, null, 0), IVT_OK, "NULL com comprimento 0");
    expectStatus(ivt_piloto_set_name(handle, null, 3), IVT_ERR_INVALID_ARGUMENT, "NULL com comprimento 3");
    expectStatus(ivt_piloto_get_name(handle, null, 5, &needed), IVT_ERR_INVALID_ARGUMENT, "buffer NULL com capacidade");
    destroy(pilot);
    expect(live() == base + 1, "vazamento em texto");
}

void testTransformRoundTrip() {
    const base = live();
    auto handle = newHandle();
    scope (exit)
        ivt_piloto_destroy(handle);
    const count = 4096;
    auto original = randomPolygon(2026, count);
    const matrix = rotationScale(30, 1.5, 12.5f, -7.25f);
    const inverse = invertAffine(matrix);

    auto forward = new float[original.length];
    expectStatus(ivt_piloto_transform(handle, original.ptr, count, matrix.ptr, forward.ptr, count), IVT_OK, "ida");
    const vsReference = maxAbsDifference(forward, transformReference(original, matrix));
    expect(vsReference <= 1e-4f, format("difere da referência D em %s", vsReference));

    auto back = new float[original.length];
    expectStatus(ivt_piloto_transform(handle, forward.ptr, count, inverse.ptr, back.ptr, count), IVT_OK, "volta");
    const roundTrip = maxAbsDifference(back, original);
    expect(roundTrip <= 1e-3f, format("ida e volta com erro %s", roundTrip));

    auto inPlace = original.dup;
    expectStatus(ivt_piloto_transform(handle, inPlace.ptr, count, matrix.ptr, inPlace.ptr, count), IVT_OK, "no lugar");
    expect(maxAbsDifference(inPlace, forward) == 0, "no lugar difere da saída separada");

    // Valores finitos: em D, new float[] nasce com NaN e a recusa viria por outro motivo
    // (falha de teste revelada pela mutação M10).
    auto overlap = new float[2 * count + 2];
    overlap[] = 1.0f;
    expectStatus(ivt_piloto_transform(handle, overlap.ptr, count, matrix.ptr, overlap.ptr + 2, count),
            IVT_ERR_INVALID_ARGUMENT, "sobreposição parcial");
    expect(lastErrorMessage().canFind("sobreposição"), "recusado por outro motivo: " ~ lastErrorMessage());

    auto small = new float[2 * count - 2];
    small[] = -1;
    expectStatus(ivt_piloto_transform(handle, original.ptr, count, matrix.ptr, small.ptr, count - 1),
            IVT_ERR_BUFFER_TOO_SMALL, "saída menor");
    foreach (v; small)
        expect(v == -1, "saída insuficiente foi escrita");

    expectStatus(ivt_piloto_transform(handle, null, 0, matrix.ptr, null, 0), IVT_OK, "count 0");
    expectStatus(ivt_piloto_transform(handle, original.ptr, count, null, forward.ptr, count),
            IVT_ERR_INVALID_ARGUMENT, "matriz NULL");
    auto withNaN = original.dup;
    withNaN[77] = float.nan;
    expectStatus(ivt_piloto_transform(handle, withNaN.ptr, count, matrix.ptr, forward.ptr, count),
            IVT_ERR_INVALID_ARGUMENT, "NaN na entrada");
    float[6] infinite = matrix;
    infinite[4] = float.infinity;
    expectStatus(ivt_piloto_transform(handle, original.ptr, count, infinite.ptr, forward.ptr, count),
            IVT_ERR_INVALID_ARGUMENT, "infinito na matriz");

    float[6] extremeInput = [0, 0, 2, 0, 0, 2];
    const inputBefore = extremeInput;
    const float[6] overflowMatrix = [float.max, 0, 0, 1, 0, 0];
    float[6] untouched = [99, 98, 97, 96, 95, 94];
    const untouchedBefore = untouched;
    expectStatus(ivt_piloto_transform(handle, extremeInput.ptr, 3, overflowMatrix.ptr, untouched.ptr, 3),
            IVT_ERR_LIMIT_EXCEEDED, "overflow de saída com entradas finitas");
    expect(untouched == untouchedBefore, "overflow escreveu resultado parcial no buffer");
    const float[6] overflowY = [1, 0, 0, float.max, 0, 0];
    expectStatus(ivt_piloto_transform(handle, extremeInput.ptr, 3, overflowY.ptr, untouched.ptr, 3),
            IVT_ERR_LIMIT_EXCEEDED, "overflow apenas no eixo Y");
    expect(untouched == untouchedBefore, "overflow Y escreveu resultado parcial no buffer");
    expectStatus(ivt_piloto_transform(handle, extremeInput.ptr, 3, overflowMatrix.ptr, extremeInput.ptr, 3),
            IVT_ERR_LIMIT_EXCEEDED, "overflow no lugar");
    expect(extremeInput == inputBefore, "overflow no lugar corrompeu entrada");
    expectStatus(ivt_piloto_transform(handle, extremeInput.ptr, 3, identity.ptr, untouched.ptr, 3),
            IVT_OK, "recuperação após limite numérico");
    expect(untouched == inputBefore, "recuperação após overflow alterou os vértices");

    auto limited = newHandle(100);
    scope (exit)
        ivt_piloto_destroy(limited);
    expectStatus(ivt_piloto_transform(limited, original.ptr, 101, matrix.ptr, forward.ptr, count),
            IVT_ERR_LIMIT_EXCEEDED, "count acima de max_vertices");
    expect(live() == base + 2, "vazamento em transformação");
}

void testSubdivideOwnership() {
    const base = live();
    auto handle = newHandle();
    foreach (uint iterations; 0 .. 7) {
        ivt_piloto_buffer* buffer;
        expectStatus(ivt_piloto_subdivide(handle, unitSquare.ptr, 4, iterations, null, null, &buffer),
                IVT_OK, format("subdivide %s", iterations));
        const count = ivt_piloto_buffer_count(buffer);
        expect(count == 4UL << iterations, format("contagem %s", count));
        const data = ivt_piloto_buffer_data(buffer)[0 .. cast(size_t)(2 * count)];
        const difference = maxAbsDifference(data, chaikinReference(unitSquare[], iterations));
        expect(difference <= 1e-6f, format("difere da referência em %s", difference));
        expect(live() == base + 2, "buffer não contado");
        ivt_piloto_buffer_free(buffer);
        expect(live() == base + 1, "buffer não liberado");
    }

    auto buffer = cast(ivt_piloto_buffer*) cast(void*) 1;
    expectStatus(ivt_piloto_subdivide(handle, unitSquare.ptr, 2, 1, null, null, &buffer),
            IVT_ERR_INVALID_ARGUMENT, "menos de 3 vértices");
    expect(buffer is null, "out_buffer não anulado na falha");
    expectStatus(ivt_piloto_subdivide(handle, unitSquare.ptr, 4, 25, null, null, &buffer),
            IVT_ERR_LIMIT_EXCEEDED, "iterations 25");
    expectStatus(ivt_piloto_subdivide(handle, unitSquare.ptr, 4, 1, null, null, null),
            IVT_ERR_INVALID_ARGUMENT, "out_buffer NULL");
    auto limited = newHandle(1000);
    auto ten = randomPolygon(7, 10);
    expectStatus(ivt_piloto_subdivide(limited, ten.ptr, 10, 7, null, null, &buffer),
            IVT_ERR_LIMIT_EXCEEDED, "10 << 7 acima de 1000");
    expect(live() == base + 2, "falha de limite alocou");
    ivt_piloto_destroy(limited);

    ivt_piloto_buffer_free(null);
    expect(ivt_piloto_buffer_data(null) is null && ivt_piloto_buffer_count(null) == 0, "acesso a buffer NULL");

    // O buffer pertence ao chamador e sobrevive ao handle que o produziu.
    expectStatus(ivt_piloto_subdivide(handle, unitSquare.ptr, 4, 3, null, null, &buffer), IVT_OK, "subdivide");
    ivt_piloto_destroy(handle);
    expect(live() == base + 1, "handle destruído, buffer deveria continuar vivo");
    const survivor = ivt_piloto_buffer_data(buffer)[0 .. cast(size_t)(2 * ivt_piloto_buffer_count(buffer))];
    expect(maxAbsDifference(survivor, chaikinReference(unitSquare[], 3)) <= 1e-6f, "buffer corrompido após destroy");
    ivt_piloto_buffer_free(buffer);

    auto pilot = Pilot.create();
    auto copied = pilot.subdivide(unitSquare[], 5);
    expect(copied.length == 2 * (4 << 5), "wrapper: tamanho");
    expect(live() == base + 1, "wrapper não liberou o buffer do módulo");
    destroy(pilot);
    expect(live() == base, "vazamento em subdivisão");
}

void testExceptionsContained() {
    const base = live();
    auto handle = newHandle();
    scope (exit)
        ivt_piloto_destroy(handle);
    static struct Case {
        int kind;
        ivt_status expected;
        string message;
    }

    static immutable Case[] cases = [
        Case(IVT_PILOTO_FAIL_STD_EXCEPTION, IVT_ERR_INTERNAL, "falha simulada"),
        Case(IVT_PILOTO_FAIL_BAD_ALLOC, IVT_ERR_OUT_OF_MEMORY, "memória insuficiente"),
        Case(IVT_PILOTO_FAIL_UNKNOWN_EXCEPTION, IVT_ERR_INTERNAL, "tipo desconhecido"),
    ];
    float[8] output;
    foreach (c; cases) {
        expectStatus(ivt_piloto_debug_fail_next(handle, c.kind), IVT_OK, "armar falha");
        expectStatus(ivt_piloto_transform(handle, unitSquare.ptr, 4, identity.ptr, output.ptr, 4), c.expected,
                format("transform com falha %s", c.kind));
        expect(lastErrorMessage().canFind(c.message), "mensagem: " ~ lastErrorMessage());
        expectStatus(ivt_piloto_transform(handle, unitSquare.ptr, 4, identity.ptr, output.ptr, 4), IVT_OK,
                "handle utilizável depois da exceção");

        expectStatus(ivt_piloto_debug_fail_next(handle, c.kind), IVT_OK, "armar falha");
        ivt_piloto_buffer* buffer;
        expectStatus(ivt_piloto_subdivide(handle, unitSquare.ptr, 4, 4, null, null, &buffer), c.expected,
                format("subdivide com falha %s", c.kind));
        expect(buffer is null, "buffer entregue apesar da exceção");
        expect(live() == base + 1, format("buffer interno vazou na exceção %s", c.kind));
    }
    expectStatus(ivt_piloto_debug_fail_next(handle, 9), IVT_ERR_INVALID_ARGUMENT, "tipo de falha inválido");
}

void testErrorPerThread() {
    expectStatus(ivt_piloto_create(null, null), IVT_ERR_INVALID_ARGUMENT, "erro na thread principal");
    const mainMessage = lastErrorMessage();
    expect(mainMessage.length > 0, "sem mensagem");

    string threadInitial = "não lido", threadMessage;
    ivt_status threadStatus = -1;
    auto thread = new Thread({
        threadInitial = lastErrorMessage();
        auto other = newHandle();
        auto big = new char[IVT_PILOTO_MAX_NAME_BYTES + 1];
        big[] = 'x';
        threadStatus = ivt_piloto_set_name(other, big.ptr, big.length);
        threadMessage = lastErrorMessage();
        ivt_piloto_destroy(other);
    });
    thread.start();
    thread.join();
    expect(threadInitial == "", "thread nova herdou mensagem: " ~ threadInitial);
    expectStatus(threadStatus, IVT_ERR_LIMIT_EXCEEDED, "erro na outra thread");
    expect(threadMessage.length > 0 && threadMessage != mainMessage, "mensagem da outra thread");
    expect(lastErrorMessage() == mainMessage, "a outra thread alterou a mensagem desta");

    char[4] tiny;
    uint64_t needed;
    expectStatus(ivt_piloto_last_error(tiny.ptr, tiny.length, &needed), IVT_ERR_BUFFER_TOO_SMALL, "last_error pequeno");
    expect(needed == mainMessage.length + 1, "needed de last_error");
    expect(lastErrorMessage() == mainMessage, "consultar a mensagem a apagou");
    auto handle = newHandle();
    ivt_piloto_destroy(handle);
    expect(lastErrorMessage() == "", "sucesso não limpou a mensagem");
}

void testCancellation() {
    const base = live();
    auto handle = newHandle();
    scope (exit)
        ivt_piloto_destroy(handle);
    expectStatus(ivt_piloto_cancel(null), IVT_ERR_INVALID_ARGUMENT, "cancel NULL");

    ivt_piloto_buffer* buffer;
    expectStatus(ivt_piloto_cancel(handle), IVT_OK, "cancel antes de iniciar");
    expectStatus(ivt_piloto_subdivide(handle, unitSquare.ptr, 4, 3, null, null, &buffer), IVT_ERR_CANCELLED,
            "pedido pendente atendido");
    expectStatus(ivt_piloto_subdivide(handle, unitSquare.ptr, 4, 3, null, null, &buffer), IVT_OK,
            "pedido consumido");
    ivt_piloto_buffer_free(buffer);

    CallbackState byCallback = {cancelAt: 2};
    expectStatus(ivt_piloto_subdivide(handle, unitSquare.ptr, 4, 6, &countingCallback, &byCallback, &buffer),
            IVT_ERR_CANCELLED, "cancelado pelo callback");
    expect(byCallback.calls == 2 && buffer is null, format("callback chamado %s vezes", byCallback.calls));

    shared int phase;
    ivt_status cancelStatus = -1;
    auto canceller = new Thread({
        while (atomicLoad(phase) != 1)
            Thread.yield();
        cancelStatus = ivt_piloto_cancel(handle);
        atomicStore(phase, 2);
    });
    canceller.start();
    CallbackState crossThread = {phase: &phase};
    const status = ivt_piloto_subdivide(handle, unitSquare.ptr, 4, 6, &crossThreadCallback, &crossThread, &buffer);
    canceller.join();
    expectStatus(cancelStatus, IVT_OK, "cancel vindo de outra thread");
    expectStatus(status, IVT_ERR_CANCELLED, "operação em curso cancelada por outra thread");
    expect(crossThread.calls == 1 && buffer is null, format("callback chamado %s vezes", crossThread.calls));

    CallbackState reentrant = {handle: handle};
    expectStatus(ivt_piloto_subdivide(handle, unitSquare.ptr, 4, 2, &reentrantCallback, &reentrant, &buffer),
            IVT_OK, "operação com tentativa reentrante");
    expectStatus(reentrant.reentrant, IVT_ERR_BUSY, "chamada reentrante no mesmo handle");
    expectStatus(reentrant.otherThread, IVT_ERR_BUSY, "chamada concorrente de outra thread");
    expect(lastErrorMessage() == "", "sucesso externo deixou a mensagem da falha reentrante");
    ivt_piloto_buffer_free(buffer);
    expect(live() == base + 1, "vazamento em cancelamento");
}

void testDExceptionThroughCallback() {
    const base = live();
    auto pilot = Pilot.create();
    auto marker = new Exception("exceção D de teste");
    bool rethrown;
    try {
        pilot.subdivide(unitSquare[], 5, (ulong done, ulong total) {
            if (done == 2)
                throw marker;
            return true;
        });
    } catch (Exception exception) {
        rethrown = exception is marker;
    }
    expect(rethrown, "a exceção D não voltou intacta ao chamador D");

    bool errorRethrown;
    try {
        pilot.subdivide(unitSquare[], 3, (ulong, ulong) {
            if (true)
                throw new Error("Error D de teste");
            return true;
        });
    } catch (Error error) {
        errorRethrown = error.msg == "Error D de teste";
    }
    expect(errorRethrown, "Error D não voltou ao chamador");
    expect(live() == base + 1, "vazamento após exceção D");
    expect(pilot.subdivide(unitSquare[], 2).length == 2 * 16, "handle inutilizado após exceção D");
    destroy(pilot);
    expect(live() == base, "vazamento final");
}

void testConcurrency() {
    const base = live();
    enum threadCount = 8, rounds = 50;
    shared int failures;
    auto firstFailure = new string[threadCount];

    void delegate() worker(int index) {
        return () {
            try {
                auto handle = newHandle();
                scope (exit)
                    ivt_piloto_destroy(handle);
                auto polygon = randomPolygon(100 + index, 1024);
                const matrix = rotationScale(index * 11, 0.5 + index, index, -index);
                const expectedTransform = transformReference(polygon, matrix);
                auto small = randomPolygon(500 + index, 16);
                const expectedChaikin = chaikinReference(small, 5);
                auto output = new float[polygon.length];
                foreach (round; 0 .. rounds) {
                    expectStatus(ivt_piloto_transform(handle, polygon.ptr, 1024, matrix.ptr, output.ptr, 1024),
                            IVT_OK, "transform concorrente");
                    expect(maxAbsDifference(output, expectedTransform) <= 1e-4f, "transform concorrente difere");
                    ivt_piloto_buffer* buffer;
                    expectStatus(ivt_piloto_subdivide(handle, small.ptr, 16, 5, null, null, &buffer), IVT_OK,
                            "subdivide concorrente");
                    const data = ivt_piloto_buffer_data(buffer)[0 .. cast(size_t)(2 * ivt_piloto_buffer_count(buffer))];
                    const ok = maxAbsDifference(data, expectedChaikin) <= 1e-5f;
                    ivt_piloto_buffer_free(buffer);
                    expect(ok, "subdivide concorrente difere");
                    const label = format("thread-%s-rodada-%s", index, round);
                    expectStatus(ivt_piloto_set_name(handle, label.ptr, label.length), IVT_OK, "nome");
                }
            } catch (Throwable throwable) {
                atomicOp!"+="(failures, 1);
                firstFailure[index] = throwable.msg;
            }
        };
    }

    Thread[] pool;
    foreach (index; 0 .. threadCount)
        pool ~= new Thread(worker(index));
    foreach (thread; pool)
        thread.start();
    foreach (thread; pool)
        thread.join();
    expect(atomicLoad(failures) == 0, format("%s threads falharam: %s", atomicLoad(failures), firstFailure));
    expect(live() == base, "vazamento com threads");

    // Mesmo handle em duas threads: cada chamada retorna OK ou BUSY, nunca outro estado.
    auto shared_ = newHandle();
    scope (exit)
        ivt_piloto_destroy(shared_);
    shared int okCount, busyCount, otherCount;
    void delegate() hammer(int index) {
        return () {
            auto polygon = randomPolygon(900 + index, 64);
            auto output = new float[polygon.length];
            const expected = transformReference(polygon, identity);
            foreach (_; 0 .. 20_000) {
                const status = ivt_piloto_transform(shared_, polygon.ptr, 64, identity.ptr, output.ptr, 64);
                if (status == IVT_OK && output == expected)
                    atomicOp!"+="(okCount, 1);
                else if (status == IVT_ERR_BUSY)
                    atomicOp!"+="(busyCount, 1);
                else
                    atomicOp!"+="(otherCount, 1);
            }
        };
    }

    auto first = new Thread(hammer(0)), second = new Thread(hammer(1));
    first.start();
    second.start();
    first.join();
    second.join();
    expect(atomicLoad(otherCount) == 0, format("%s chamadas com estado inesperado", atomicLoad(otherCount)));
    expect(atomicLoad(okCount) + atomicLoad(busyCount) == 40_000, "chamadas perdidas");
    concurrencyNote = format("mesmo handle: %s OK, %s BUSY em 40000", atomicLoad(okCount), atomicLoad(busyCount));
}

__gshared string concurrencyNote;

void testGcDuringCallback() {
    const base = live();
    auto pilot = Pilot.create();
    auto input = randomPolygon(31, 32);
    size_t collections;
    auto result = pilot.subdivide(input, 6, (ulong done, ulong total) {
        foreach (_; 0 .. 200) {
            auto junk = new int[256];
            junk[0] = cast(int) done;
        }
        GC.collect();
        GC.minimize();
        ++collections;
        return true;
    });
    expect(collections == 6, format("callback chamado %s vezes", collections));
    expect(maxAbsDifference(result, chaikinReference(input, 6)) <= 1e-5f, "resultado alterado por coleta do GC");
    destroy(pilot);
    expect(live() == base, "vazamento com GC");
}

TestResult[] runCoreTests() {
    return [
        runTest("T01", "versao", &testVersion),
        runTest("T02", "criar_destruir", &testCreateDestroy),
        runTest("T03", "configuracao_versionada", &testVersionedConfig),
        runTest("T04", "texto_utf8_ida_volta", &testUtf8RoundTrip),
        runTest("T05", "transformacao_ida_volta", &testTransformRoundTrip),
        runTest("T06", "subdivisao_e_propriedade", &testSubdivideOwnership),
        runTest("T07", "excecoes_cpp_contidas", &testExceptionsContained),
        runTest("T08", "erro_por_thread", &testErrorPerThread),
        runTest("T09", "cancelamento_e_reentrancia", &testCancellation),
        runTest("T10", "excecao_d_no_callback", &testDExceptionThroughCallback),
        runTest("T11", "concorrencia", &testConcurrency),
        runTest("T12", "gc_durante_callback", &testGcDuringCallback),
    ];
}
