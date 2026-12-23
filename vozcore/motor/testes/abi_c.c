/* Compilado como C puro: garante que o cabeçalho serve a programas em C, como
 * um futuro plugin do OBS Studio, e fixa o formato das estruturas da ABI. */
#include "vozcore/vozcore.h"

#include <stddef.h>

typedef char tamanho_do_nivel[sizeof(vz_nivel) == 24 ? 1 : -1];
typedef char posicao_rms[offsetof(vz_nivel, rms_dbfs) == 8 ? 1 : -1];
typedef char posicao_pico[offsetof(vz_nivel, pico_dbfs) == 12 ? 1 : -1];
typedef char posicao_saturou[offsetof(vz_nivel, saturou) == 16 ? 1 : -1];
typedef char posicao_invalidas[offsetof(vz_nivel, invalidas) == 20 ? 1 : -1];

int main(void) {
    const float amostras[160] = {0};
    vz_motor* motor = NULL;
    vz_nivel nivel;
    uint32_t blocos = 0;
    int certo = vz_versao_abi() == VZ_VERSAO_ABI && vz_criar(16000, &motor) == VZ_OK &&
                vz_alimentar(motor, amostras, 160, NULL) == VZ_OK &&
                vz_processar(motor, &blocos) == VZ_OK && blocos == 1 &&
                vz_ler_nivel(motor, &nivel) == VZ_OK && nivel.rms_dbfs == -120.0f;
    vz_destruir(motor);
    return certo ? 0 : 1;
}
