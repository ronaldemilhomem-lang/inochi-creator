/*
    Copyright © 2026, InochiVTuber contributors
    Distributed under the 2-Clause BSD License, see LICENSE file.
    SPDX-License-Identifier: BSD-2-Clause

    Protótipos da ABI do módulo piloto, na ordem de ivt_piloto.h. No modo estático são as
    próprias funções ligadas; no modo dinâmico servem só para derivar os tipos dos ponteiros.
*/
module ivt.piloto.prototypes;

import core.stdc.stdint;
import ivt.piloto.types;

extern (C) @nogc nothrow:

uint32_t ivt_piloto_abi_version();
ivt_status ivt_piloto_last_error(char* buffer, uint64_t capacity, uint64_t* out_needed);
ivt_status ivt_piloto_create(const(ivt_piloto_config)* config, ivt_piloto** out_handle);
void ivt_piloto_destroy(ivt_piloto* handle);
ivt_status ivt_piloto_set_name(ivt_piloto* handle, const(char)* utf8, uint64_t length);
ivt_status ivt_piloto_get_name(ivt_piloto* handle, char* buffer, uint64_t capacity, uint64_t* out_needed);
ivt_status ivt_piloto_transform(ivt_piloto* handle, const(float)* in_xy, uint64_t count,
        const(float)* matrix6, float* out_xy, uint64_t out_capacity);
ivt_status ivt_piloto_subdivide(ivt_piloto* handle, const(float)* in_xy, uint64_t count,
        uint32_t iterations, ivt_progress_fn progress, void* user_data, ivt_piloto_buffer** out_buffer);
ivt_status ivt_piloto_cancel(ivt_piloto* handle);
const(float)* ivt_piloto_buffer_data(const(ivt_piloto_buffer)* buffer);
uint64_t ivt_piloto_buffer_count(const(ivt_piloto_buffer)* buffer);
void ivt_piloto_buffer_free(ivt_piloto_buffer* buffer);
uint64_t ivt_piloto_debug_live_objects();
ivt_status ivt_piloto_debug_fail_next(ivt_piloto* handle, int32_t kind);
