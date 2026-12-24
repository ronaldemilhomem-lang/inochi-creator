#pragma once

#include <cstdint>
#include <vector>

struct Aparencia {
    bool fundo = true;
    bool microfone = true;
    bool estado = true;
    bool volume = true;
    int transparencia = 15; // do fundo, em %
};

inline constexpr int largura = 520;
inline constexpr int altura = 120;
inline constexpr int segmentos = 16;

// Desenha o que não é texto, em BGRA com alfa já multiplicado. É feito no
// processador e só quando algo muda, então não exige placa de vídeo.
void desenhar(std::vector<std::uint8_t>& pixels, const Aparencia& a, bool falando, int acesos);
