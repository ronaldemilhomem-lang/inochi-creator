/* Compilado como C puro: garante que o cabeçalho serve a programas em C e fixa o
 * formato das estruturas da ABI. */
#include "vozcore/pngtube.h"

#include <stddef.h>

#define FIXAR(nome, condicao) typedef char nome[(condicao) ? 1 : -1]
FIXAR(evento_tamanho, sizeof(vp_evento) == 56);
FIXAR(evento_som, offsetof(vp_evento, som) == 44);
FIXAR(voz_tamanho, sizeof(vp_voz) == 112);
FIXAR(voz_som, offsetof(vp_voz, som) == 68);
FIXAR(voz_espera, offsetof(vp_voz, espera_ms) == 104);

int main(void) {
    vp_modulo* modulo = NULL;
    vp_evento e = {0};
    vp_voz v;
    int certo;
    e.tipo = VP_QUADRO;
    e.voz = 1;
    e.volume_dbfs = -20;
    certo = vp_versao_abi() == VP_VERSAO_ABI && vp_criar(0, &modulo) == VP_OK && vp_publicar(modulo, &e, 1) == VP_OK &&
            vp_avancar(modulo, 10) == VP_OK && vp_ler_voz(modulo, &v) == VP_OK && v.falando == 1 && v.volume_dbfs == -20.0f;
    vp_destruir(modulo);
    return certo ? 0 : 1;
}
