/*
    Copyright © 2026, InochiVTuber contributors
    Distributed under the 2-Clause BSD License, see LICENSE file.
    SPDX-License-Identifier: BSD-2-Clause

    Módulo piloto da P03: exercita o contrato ABI C v1 (docs/abi/CONTRATO.md) com
    entradas e saídas de geometria 2D, texto UTF-8, cancelamento e falhas simuladas.
    Não é recurso do editor e não é distribuído.

    Unidades: contagens e capacidades de vértices são em vértices (2 float32 cada:
    x, y intercalados); capacidades de texto são em bytes, incluindo o NUL final.
*/
#ifndef IVT_PILOTO_H
#define IVT_PILOTO_H

#include "ivt/abi.h"

#ifndef IVT_PILOTO_ABI_MAJOR
#  define IVT_PILOTO_ABI_MAJOR 1
#endif
#define IVT_PILOTO_ABI_MINOR 0
#define IVT_PILOTO_ABI_VERSION IVT_VERSION_MAKE(IVT_PILOTO_ABI_MAJOR, IVT_PILOTO_ABI_MINOR)

#define IVT_PILOTO_API IVT_EXTERN_C IVT_EXPORT

/* Handles opacos: criados e liberados somente pelo módulo. */
typedef struct ivt_piloto ivt_piloto;
typedef struct ivt_piloto_buffer ivt_piloto_buffer;

/* Configuração versionada por tamanho. O chamador preenche struct_size com o sizeof da
   estrutura que conhece. Bytes além do que o módulo conhece precisam ser zero. */
typedef struct ivt_piloto_config {
    uint32_t struct_size;   /* >= IVT_PILOTO_CONFIG_SIZE_V1 */
    uint32_t flags;         /* reservado: 0 */
    uint64_t max_vertices;  /* 0 = IVT_PILOTO_DEFAULT_MAX_VERTICES */
} ivt_piloto_config;

#define IVT_PILOTO_CONFIG_SIZE_V1        16u
#define IVT_PILOTO_DEFAULT_MAX_VERTICES  (UINT64_C(1) << 20)
#define IVT_PILOTO_HARD_MAX_VERTICES     (UINT64_C(1) << 28)
#define IVT_PILOTO_MAX_NAME_BYTES        256u
#define IVT_PILOTO_MAX_ITERATIONS        24u

/* Falhas simuladas (somente teste; ver ivt_piloto_debug_fail_next). */
#define IVT_PILOTO_FAIL_NONE              0
#define IVT_PILOTO_FAIL_STD_EXCEPTION     1
#define IVT_PILOTO_FAIL_BAD_ALLOC         2
#define IVT_PILOTO_FAIL_UNKNOWN_EXCEPTION 3

/* Assinatura congelada para sempre: o carregador chama esta função antes de qualquer outra. */
IVT_PILOTO_API uint32_t IVT_CALL ivt_piloto_abi_version(void) IVT_NOEXCEPT;

/* Mensagem do último erro na thread chamadora (UTF-8, diagnóstico; a interface usa o código).
   Não altera o erro guardado. out_needed (opcional) recebe o tamanho com o NUL. */
IVT_PILOTO_API ivt_status IVT_CALL ivt_piloto_last_error(char* buffer, uint64_t capacity,
                                                         uint64_t* out_needed) IVT_NOEXCEPT;

/* config pode ser NULL (padrões). Em falha, *out_handle recebe NULL. */
IVT_PILOTO_API ivt_status IVT_CALL ivt_piloto_create(const ivt_piloto_config* config,
                                                     ivt_piloto** out_handle) IVT_NOEXCEPT;
/* Aceita NULL. Não pode ser chamada enquanto outra thread usa o handle. */
IVT_PILOTO_API void IVT_CALL ivt_piloto_destroy(ivt_piloto* handle) IVT_NOEXCEPT;

/* Texto UTF-8 válido, sem NUL interno, até IVT_PILOTO_MAX_NAME_BYTES bytes. */
IVT_PILOTO_API ivt_status IVT_CALL ivt_piloto_set_name(ivt_piloto* handle, const char* utf8,
                                                       uint64_t length) IVT_NOEXCEPT;
/* Padrão de duas chamadas: com capacidade insuficiente retorna IVT_ERR_BUFFER_TOO_SMALL,
   informa *out_needed e não escreve no buffer. */
IVT_PILOTO_API ivt_status IVT_CALL ivt_piloto_get_name(ivt_piloto* handle, char* buffer,
                                                       uint64_t capacity,
                                                       uint64_t* out_needed) IVT_NOEXCEPT;

/* Afim 2x3 [a b c d tx ty]: x' = a*x + c*y + tx; y' = b*x + d*y + ty.
   Saída do chamador (out_capacity em vértices). out_xy == in_xy é permitido;
   sobreposição parcial não é. Entradas não finitas: INVALID_ARGUMENT. Resultado
   não finito por overflow: LIMIT_EXCEEDED, sem escrever nada em out_xy. */
IVT_PILOTO_API ivt_status IVT_CALL ivt_piloto_transform(ivt_piloto* handle, const float* in_xy,
                                                        uint64_t count, const float* matrix6,
                                                        float* out_xy,
                                                        uint64_t out_capacity) IVT_NOEXCEPT;

/* Subdivisão de Chaikin de um polígono fechado: count * 2^iterations vértices.
   Saída alocada pelo módulo: liberar com ivt_piloto_buffer_free. Em falha, *out_buffer = NULL.
   progress pode ser NULL. Cancelável por callback ou por ivt_piloto_cancel. */
IVT_PILOTO_API ivt_status IVT_CALL ivt_piloto_subdivide(ivt_piloto* handle, const float* in_xy,
                                                        uint64_t count, uint32_t iterations,
                                                        ivt_progress_fn progress, void* user_data,
                                                        ivt_piloto_buffer** out_buffer) IVT_NOEXCEPT;

/* Única função segura para chamar de outra thread durante uma operação no handle.
   O pedido fica pendente até ser atendido pela próxima operação cancelável. */
IVT_PILOTO_API ivt_status IVT_CALL ivt_piloto_cancel(ivt_piloto* handle) IVT_NOEXCEPT;

/* Leitura do buffer do módulo. Aceitam NULL (retornam NULL / 0). */
IVT_PILOTO_API const float* IVT_CALL ivt_piloto_buffer_data(const ivt_piloto_buffer* buffer) IVT_NOEXCEPT;
IVT_PILOTO_API uint64_t IVT_CALL ivt_piloto_buffer_count(const ivt_piloto_buffer* buffer) IVT_NOEXCEPT;
IVT_PILOTO_API void IVT_CALL ivt_piloto_buffer_free(ivt_piloto_buffer* buffer) IVT_NOEXCEPT;

/* Diagnóstico de teste: objetos vivos (handles + buffers) e falha simulada na próxima operação. */
IVT_PILOTO_API uint64_t IVT_CALL ivt_piloto_debug_live_objects(void) IVT_NOEXCEPT;
IVT_PILOTO_API ivt_status IVT_CALL ivt_piloto_debug_fail_next(ivt_piloto* handle,
                                                              int32_t kind) IVT_NOEXCEPT;

#endif /* IVT_PILOTO_H */
