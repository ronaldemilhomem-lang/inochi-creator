/*
    Copyright © 2026, InochiVTuber contributors
    Distributed under the 2-Clause BSD License, see LICENSE file.
    SPDX-License-Identifier: BSD-2-Clause

    Convenções comuns da ABI C do InochiVTuber (contrato v1: docs/abi/CONTRATO.md).
    Este arquivo é C puro (C11) e não depende de C++, STL ou exceções.
*/
#ifndef IVT_ABI_H
#define IVT_ABI_H

#include <stdint.h>

/* Versão deste contrato comum (regras gerais, não a versão de cada módulo). */
#define IVT_ABI_CONTRACT_VERSION 1

/* ---- Exportação e convenção de chamada ------------------------------------------- */
#if defined(_WIN32)
#  define IVT_CALL __cdecl
#  if defined(IVT_BUILDING_SHARED)
#    define IVT_EXPORT __declspec(dllexport)
#  else
#    define IVT_EXPORT
#  endif
#else
#  define IVT_CALL
#  if defined(IVT_BUILDING_SHARED)
#    define IVT_EXPORT __attribute__((visibility("default")))
#  else
#    define IVT_EXPORT
#  endif
#endif

#ifdef __cplusplus
#  define IVT_EXTERN_C extern "C"
#  define IVT_NOEXCEPT noexcept
#else
#  define IVT_EXTERN_C
#  define IVT_NOEXCEPT
#endif

/* ---- Códigos de estado ------------------------------------------------------------- */
/* 0 = sucesso; 1..63 comuns a todos os módulos; 64..127 específicos de cada módulo. */
typedef int32_t ivt_status;

#define IVT_OK                    0
#define IVT_ERR_INVALID_ARGUMENT  1  /* ponteiro nulo, valor fora do domínio, UTF-8 inválido */
#define IVT_ERR_BUFFER_TOO_SMALL  2  /* capacidade insuficiente; o tamanho necessário é informado */
#define IVT_ERR_OUT_OF_MEMORY     3  /* alocação falhou dentro do módulo */
#define IVT_ERR_CANCELLED         4  /* cancelamento atendido; nenhum resultado parcial entregue */
#define IVT_ERR_LIMIT_EXCEEDED    5  /* entrada ou resultado acima de um limite documentado */
#define IVT_ERR_UNSUPPORTED       6  /* flag, campo futuro ou recurso que esta versão não atende */
#define IVT_ERR_BUSY              7  /* o handle já executa outra operação (inclui reentrância) */
#define IVT_ERR_INTERNAL          8  /* exceção capturada ou invariante violada no módulo */
#define IVT_ERR_COMMON_LAST       63
#define IVT_ERR_MODULE_FIRST      64

/* ---- Versão de ABI de um módulo ---------------------------------------------------- */
/* 16 bits altos: maior (incompatível); 16 bits baixos: menor (somente acréscimos). */
#define IVT_VERSION_MAKE(major, minor) \
    ((uint32_t)((((uint32_t)(major)) << 16) | (((uint32_t)(minor)) & 0xFFFFu)))
#define IVT_VERSION_MAJOR(version) (((uint32_t)(version)) >> 16)
#define IVT_VERSION_MINOR(version) (((uint32_t)(version)) & 0xFFFFu)

/* ---- Progresso e cancelamento cooperativo ------------------------------------------ */
/* Chamado de forma síncrona, na mesma thread que chamou a função do módulo.
   Retornar IVT_PROGRESS_CANCEL encerra a operação com IVT_ERR_CANCELLED.
   O callback não pode lançar exceção nem fazer unwind através do módulo. */
typedef int32_t (IVT_CALL *ivt_progress_fn)(void* user_data, uint64_t done, uint64_t total);

#define IVT_PROGRESS_CONTINUE 0
#define IVT_PROGRESS_CANCEL   1

#endif /* IVT_ABI_H */
