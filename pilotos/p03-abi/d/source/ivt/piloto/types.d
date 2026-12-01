/*
    Copyright © 2026, InochiVTuber contributors
    Distributed under the 2-Clause BSD License, see LICENSE file.
    SPDX-License-Identifier: BSD-2-Clause

    Tipos e constantes espelhados de native/include/ivt/abi.h e ivt_piloto.h.
    tools/abi_pilot.py confere que os valores daqui e dos cabeçalhos C coincidem.
*/
module ivt.piloto.types;

import core.stdc.stdint;

alias ivt_status = int32_t;

enum : ivt_status {
    IVT_OK = 0,
    IVT_ERR_INVALID_ARGUMENT = 1,
    IVT_ERR_BUFFER_TOO_SMALL = 2,
    IVT_ERR_OUT_OF_MEMORY = 3,
    IVT_ERR_CANCELLED = 4,
    IVT_ERR_LIMIT_EXCEEDED = 5,
    IVT_ERR_UNSUPPORTED = 6,
    IVT_ERR_BUSY = 7,
    IVT_ERR_INTERNAL = 8,
}

enum int32_t IVT_PROGRESS_CONTINUE = 0;
enum int32_t IVT_PROGRESS_CANCEL = 1;

/// Callback de progresso: síncrono, na thread chamadora, nunca lança (nothrow obrigatório).
alias ivt_progress_fn = extern (C) int32_t function(void* user_data, uint64_t done, uint64_t total) nothrow;

enum uint32_t IVT_PILOTO_ABI_MAJOR = 1;
enum uint32_t IVT_PILOTO_ABI_MINOR = 0;

enum uint32_t IVT_PILOTO_CONFIG_SIZE_V1 = 16;
enum uint64_t IVT_PILOTO_DEFAULT_MAX_VERTICES = 1UL << 20;
enum uint64_t IVT_PILOTO_HARD_MAX_VERTICES = 1UL << 28;
enum uint32_t IVT_PILOTO_MAX_NAME_BYTES = 256;
enum uint32_t IVT_PILOTO_MAX_ITERATIONS = 24;

enum int32_t IVT_PILOTO_FAIL_NONE = 0;
enum int32_t IVT_PILOTO_FAIL_STD_EXCEPTION = 1;
enum int32_t IVT_PILOTO_FAIL_BAD_ALLOC = 2;
enum int32_t IVT_PILOTO_FAIL_UNKNOWN_EXCEPTION = 3;

/// Handles opacos: o lado D nunca conhece o conteúdo.
struct ivt_piloto;
/// ditto
struct ivt_piloto_buffer;

struct ivt_piloto_config {
    uint32_t struct_size;
    uint32_t flags;
    uint64_t max_vertices;
}

static assert(ivt_piloto_config.sizeof == IVT_PILOTO_CONFIG_SIZE_V1);
static assert(ivt_piloto_config.struct_size.offsetof == 0);
static assert(ivt_piloto_config.flags.offsetof == 4);
static assert(ivt_piloto_config.max_vertices.offsetof == 8);
static assert(ivt_status.sizeof == 4);

uint32_t ivtVersionMake(uint32_t major, uint32_t minor) pure nothrow @nogc @safe {
    return (major << 16) | (minor & 0xFFFF);
}

uint32_t ivtVersionMajor(uint32_t ver) pure nothrow @nogc @safe {
    return ver >> 16;
}

uint32_t ivtVersionMinor(uint32_t ver) pure nothrow @nogc @safe {
    return ver & 0xFFFF;
}

/// Regra do contrato: maior igual e menor maior ou igual ao exigido pelo chamador.
bool abiCompatible(uint32_t actual, uint32_t requiredMajor = IVT_PILOTO_ABI_MAJOR,
        uint32_t requiredMinor = IVT_PILOTO_ABI_MINOR) pure nothrow @nogc @safe {
    return ivtVersionMajor(actual) == requiredMajor && ivtVersionMinor(actual) >= requiredMinor;
}

string statusName(ivt_status status) pure nothrow @safe {
    switch (status) {
    case IVT_OK: return "IVT_OK";
    case IVT_ERR_INVALID_ARGUMENT: return "IVT_ERR_INVALID_ARGUMENT";
    case IVT_ERR_BUFFER_TOO_SMALL: return "IVT_ERR_BUFFER_TOO_SMALL";
    case IVT_ERR_OUT_OF_MEMORY: return "IVT_ERR_OUT_OF_MEMORY";
    case IVT_ERR_CANCELLED: return "IVT_ERR_CANCELLED";
    case IVT_ERR_LIMIT_EXCEEDED: return "IVT_ERR_LIMIT_EXCEEDED";
    case IVT_ERR_UNSUPPORTED: return "IVT_ERR_UNSUPPORTED";
    case IVT_ERR_BUSY: return "IVT_ERR_BUSY";
    case IVT_ERR_INTERNAL: return "IVT_ERR_INTERNAL";
    default: return "status desconhecido";
    }
}
