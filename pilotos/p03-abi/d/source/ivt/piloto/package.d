/*
    Copyright © 2026, InochiVTuber contributors
    Distributed under the 2-Clause BSD License, see LICENSE file.
    SPDX-License-Identifier: BSD-2-Clause

    Camada D segura sobre a ABI C: é o padrão que os adaptadores do editor devem seguir.
      - Handles em struct não copiável com destrutor (RAII).
      - Códigos de estado viram exceções D só do lado D, depois que o módulo retornou.
      - Callbacks D passam por um trampolim nothrow: a exceção D é guardada, o módulo
        recebe "cancelar" e a exceção é relançada em D após o retorno.
      - Buffers do módulo são copiados para memória D e liberados pela função do módulo.
*/
module ivt.piloto;

public import ivt.piloto.c;

import core.stdc.stdint;

class IvtError : Exception {
    ivt_status status;

    this(ivt_status status, string message, string file = __FILE__, size_t line = __LINE__) @safe pure nothrow {
        this.status = status;
        super(statusName(status) ~ (message.length ? ": " ~ message : ""), file, line);
    }
}

/// Mensagem do último erro da thread atual (padrão de duas chamadas).
string lastErrorMessage() nothrow {
    uint64_t needed;
    ivt_piloto_last_error(null, 0, &needed);
    if (needed <= 1)
        return "";
    auto buffer = new char[cast(size_t) needed];
    if (ivt_piloto_last_error(buffer.ptr, needed, &needed) != IVT_OK)
        return "";
    return cast(string) buffer[0 .. $ - 1];
}

void check(ivt_status status, string file = __FILE__, size_t line = __LINE__) {
    if (status != IVT_OK)
        throw new IvtError(status, lastErrorMessage(), file, line);
}

private struct ProgressContext {
    bool delegate(ulong done, ulong total) callback;
    Throwable pending;
}

private extern (C) int32_t progressTrampoline(void* userData, uint64_t done, uint64_t total) nothrow {
    auto context = cast(ProgressContext*) userData;
    try {
        return context.callback(done, total) ? IVT_PROGRESS_CONTINUE : IVT_PROGRESS_CANCEL;
    } catch (Throwable throwable) {
        context.pending = throwable;
        return IVT_PROGRESS_CANCEL;
    }
}

struct Pilot {
    private ivt_piloto* handle_;

    @disable this(this);

    static Pilot create(ulong maxVertices = 0) {
        ivt_piloto_config config = {
            struct_size: ivt_piloto_config.sizeof, flags: 0, max_vertices: maxVertices
        };
        ivt_piloto* handle;
        check(ivt_piloto_create(&config, &handle));
        return Pilot(handle);
    }

    ~this() {
        if (handle_ !is null)
            ivt_piloto_destroy(handle_);
        handle_ = null;
    }

    inout(ivt_piloto)* raw() inout nothrow @nogc {
        return handle_;
    }

    void name(scope const(char)[] text) {
        check(ivt_piloto_set_name(handle_, text.ptr, text.length));
    }

    string name() {
        uint64_t needed;
        const first = ivt_piloto_get_name(handle_, null, 0, &needed);
        if (first != IVT_ERR_BUFFER_TOO_SMALL)
            check(first);
        auto buffer = new char[cast(size_t) needed];
        check(ivt_piloto_get_name(handle_, buffer.ptr, needed, &needed));
        return cast(string) buffer[0 .. $ - 1];
    }

    void transform(scope const(float)[] input, ref const float[6] matrix, scope float[] output) {
        if (input.length % 2 != 0 || output.length % 2 != 0)
            throw new IvtError(IVT_ERR_INVALID_ARGUMENT, "coordenadas XY exigem pares completos na entrada e na saída");
        check(ivt_piloto_transform(handle_, input.ptr, input.length / 2, matrix.ptr,
                output.ptr, output.length / 2));
    }

    /// O resultado é memória D; o buffer do módulo é liberado antes de retornar.
    float[] subdivide(scope const(float)[] polygon, uint iterations,
            bool delegate(ulong done, ulong total) progress = null) {
        if (polygon.length % 2 != 0)
            throw new IvtError(IVT_ERR_INVALID_ARGUMENT, "coordenadas XY do polígono exigem pares completos");
        ProgressContext context = ProgressContext(progress);
        ivt_piloto_buffer* buffer;
        const status = ivt_piloto_subdivide(handle_, polygon.ptr, polygon.length / 2, iterations,
                progress is null ? null : &progressTrampoline, &context, &buffer);
        if (context.pending !is null) {
            ivt_piloto_buffer_free(buffer); // sempre NULL aqui; liberar é inofensivo
            throw context.pending;
        }
        check(status);
        scope (exit)
            ivt_piloto_buffer_free(buffer);
        const count = ivt_piloto_buffer_count(buffer);
        return ivt_piloto_buffer_data(buffer)[0 .. cast(size_t)(2 * count)].dup;
    }

    void cancel() {
        check(ivt_piloto_cancel(handle_));
    }
}
