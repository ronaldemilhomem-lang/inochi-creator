/*
    Copyright © 2026, InochiVTuber contributors
    Distributed under the 2-Clause BSD License, see LICENSE file.
    SPDX-License-Identifier: BSD-2-Clause

    P15: padrão de teste compartilhado pelo remetente (p15_enviar.cpp) e pelo receptor
    (p15_receber.cpp). Cada quadro é uma função só de (x, y, quadro, semente), em RGBA com alfa
    pré-multiplicado (r, g, b <= a), como o Inochi2D desenha. O receptor refaz o quadro esperado
    e compara byte a byte.

    Os 4 primeiros pixels da linha 0 são o cabeçalho e não seguem o padrão:
      0: 'I' 'V' 'T' '5'
      1: número do quadro (uint32, little endian)
      2: QueryPerformanceCounter na hora do envio, 32 bits baixos
      3: idem, 32 bits altos
    O cabeçalho dá a latência de ponta a ponta (mesma máquina, mesmo relógio).
*/
#pragma once
#include <stdint.h>
#include <string.h>

static const int P15_CABECALHO = 4;

static inline void p15_pixel(uint8_t* p, uint32_t x, uint32_t y, uint32_t q, uint32_t s)
{
    // alfa percorre os 256 valores em cada linha, deslocado por quadro e linha
    uint32_t a = (x + y * 3u + q * 7u + s * 13u) & 255u;
    uint32_t cr = (x * 5u + q) & 255u;
    uint32_t cg = (y * 3u + q * 2u + s) & 255u;
    uint32_t cb = ((x ^ y) + q * 3u) & 255u;
    // pré-multiplicado: cor * alfa / 255, arredondado
    p[0] = (uint8_t)((cr * a + 127u) / 255u);
    p[1] = (uint8_t)((cg * a + 127u) / 255u);
    p[2] = (uint8_t)((cb * a + 127u) / 255u);
    p[3] = (uint8_t)a;
}

static inline void p15_quadro(uint8_t* rgba, uint32_t w, uint32_t h, uint32_t q, uint32_t s, uint64_t qpc)
{
    for (uint32_t y = 0; y < h; y++) {
        uint8_t* linha = rgba + (size_t)y * w * 4;
        for (uint32_t x = 0; x < w; x++)
            p15_pixel(linha + x * 4, x, y, q, s);
    }
    if (w >= (uint32_t)P15_CABECALHO && h >= 1) {
        rgba[0] = 'I'; rgba[1] = 'V'; rgba[2] = 'T'; rgba[3] = '5';
        memcpy(rgba + 4, &q, 4);
        uint32_t lo = (uint32_t)(qpc & 0xffffffffu), hi = (uint32_t)(qpc >> 32);
        memcpy(rgba + 8, &lo, 4);
        memcpy(rgba + 12, &hi, 4);
    }
}
