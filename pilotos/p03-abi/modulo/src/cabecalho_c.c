/*
    Copyright © 2026, InochiVTuber contributors
    Distributed under the 2-Clause BSD License, see LICENSE file.
    SPDX-License-Identifier: BSD-2-Clause

    Verificação de compilação: os cabeçalhos públicos precisam ser C11 válido, sem C++.
    Não gera código usado pelos testes.
*/
#include <stddef.h>

#include "ivt_piloto.h"

_Static_assert(sizeof(ivt_piloto_config) == IVT_PILOTO_CONFIG_SIZE_V1, "layout de ivt_piloto_config");
_Static_assert(offsetof(ivt_piloto_config, max_vertices) == 8, "layout de ivt_piloto_config");
_Static_assert(sizeof(ivt_status) == 4, "ivt_status tem 32 bits");
_Static_assert(IVT_VERSION_MAJOR(IVT_PILOTO_ABI_VERSION) == IVT_PILOTO_ABI_MAJOR, "versão");

/* Garante que os tipos de ponteiro de função dos protótipos são expressáveis em C. */
typedef ivt_status (IVT_CALL *ivt_piloto_subdivide_fn)(ivt_piloto*, const float*, uint64_t, uint32_t,
                                                       ivt_progress_fn, void*, ivt_piloto_buffer**);

ivt_piloto_subdivide_fn ivt_piloto_cabecalho_c_referencia(void);
ivt_piloto_subdivide_fn ivt_piloto_cabecalho_c_referencia(void) {
    return (ivt_piloto_subdivide_fn)0;
}
