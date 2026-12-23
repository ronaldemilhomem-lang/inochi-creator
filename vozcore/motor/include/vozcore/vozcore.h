/* Interface C do motor VozCore. É o único ponto de contato com outros
 * programas; nenhum tipo ou exceção de C++ atravessa esta fronteira. */
#ifndef VOZCORE_H
#define VOZCORE_H

#include <stdint.h>

#if defined(_WIN32)
#  if defined(VOZCORE_EXPORTAR)
#    define VZ_API __declspec(dllexport)
#  else
#    define VZ_API __declspec(dllimport)
#  endif
#else
#  define VZ_API __attribute__((visibility("default")))
#endif

#ifdef __cplusplus
extern "C" {
#endif

/* Aumenta sempre que uma função ou estrutura existente muda. */
#define VZ_VERSAO_ABI 1

typedef struct vz_motor vz_motor;

typedef enum vz_status {
    VZ_OK = 0,
    VZ_ARGUMENTO_INVALIDO = 1,
    VZ_SEM_MEMORIA = 2,
    VZ_SEM_DADOS = 3 /* ainda não há um bloco completo medido */
} vz_status;

/* Medida de um bloco de 10 ms. Níveis em dBFS, com piso de -120. */
typedef struct vz_nivel {
    uint64_t bloco;           /* número do bloco, a partir de 0 */
    float rms_dbfs;
    float pico_dbfs;
    uint32_t saturou;         /* 1 se alguma amostra chegou a 0 dBFS */
    uint32_t invalidas;       /* amostras NaN ou infinitas, trocadas por zero */
} vz_nivel;

VZ_API uint32_t vz_versao_abi(void);
VZ_API const char* vz_versao(void); /* texto UTF-8, memória do motor */

/* taxa_hz: 8000 a 192000. O áudio é mono, float de 32 bits, de -1 a 1. */
VZ_API vz_status vz_criar(uint32_t taxa_hz, vz_motor** saida);
VZ_API void vz_destruir(vz_motor* motor); /* aceita nulo */

/* Guarda amostras sem bloquear nem alocar. Pode ser chamada pela thread de
 * áudio enquanto outra thread chama vz_processar. Se a fila encher, o que não
 * couber é descartado e somado em vz_descartadas. */
VZ_API vz_status vz_alimentar(vz_motor* motor, const float* amostras,
                              uint32_t quantidade, uint32_t* aceitas);

/* Mede todos os blocos completos da fila. Use uma única thread para
 * vz_processar e vz_ler_nivel. */
VZ_API vz_status vz_processar(vz_motor* motor, uint32_t* blocos);
VZ_API vz_status vz_ler_nivel(const vz_motor* motor, vz_nivel* saida);
VZ_API uint64_t vz_descartadas(const vz_motor* motor);

#ifdef __cplusplus
}
#endif
#endif
