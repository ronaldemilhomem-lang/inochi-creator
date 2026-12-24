/* Compilado como C puro: garante que o cabeçalho serve a programas em C, como
 * um futuro plugin do OBS Studio, e fixa o formato das estruturas da ABI. */
#include "vozcore/vozcore.h"

#include <stddef.h>

#define FIXAR(nome, condicao) typedef char nome[(condicao) ? 1 : -1]
FIXAR(quadro_tamanho, sizeof(vz_quadro) == 672);
FIXAR(quadro_rms, offsetof(vz_quadro, rms_dbfs) == 8);
FIXAR(quadro_voz, offsetof(vz_quadro, voz) == 24);
FIXAR(quadro_latencia, offsetof(vz_quadro, latencia_ms) == 32);
FIXAR(quadro_f0, offsetof(vz_quadro, f0_hz) == 44);
FIXAR(quadro_espectro, offsetof(vz_quadro, espectro_db) == 148);
FIXAR(quadro_fonema, offsetof(vz_quadro, fonema) == 660);
FIXAR(quadro_palpite, offsetof(vz_quadro, palpite) == 664);
FIXAR(fonema_tamanho, sizeof(vz_fonema) == 32);
FIXAR(palavra_tamanho, sizeof(vz_palavra) == 32);
FIXAR(qualidade_tamanho, sizeof(vz_qualidade) == 20);
FIXAR(microfone_tamanho, sizeof(vz_microfone) == 516);
FIXAR(captura_tamanho, sizeof(vz_captura) == 32);
FIXAR(captura_descontinuidades, offsetof(vz_captura, descontinuidades) == 24);

int main(void) {
    const float amostras[160] = {0};
    vz_motor* motor = NULL;
    vz_quadro quadro;
    uint32_t n = 0;
    int certo = vz_versao_abi() == VZ_VERSAO_ABI && vz_criar(16000, &motor) == VZ_OK &&
                vz_alimentar(motor, amostras, 160) == VZ_OK &&
                vz_processar(motor, &n) == VZ_OK && n == 1 &&
                vz_ler_quadros(motor, &quadro, 1, &n) == VZ_OK && quadro.rms_dbfs == -120.0f;
    vz_destruir(motor);
    return certo ? 0 : 1;
}
