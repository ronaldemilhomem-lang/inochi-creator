#pragma once

#include <cstddef>
#include <cstdint>
#include <span>
#include <vector>

namespace vozcore {

// Converte a taxa de amostragem com um filtro FIR polifásico (seno cardinal com
// janela de Kaiser). A fase é linear, então a forma dos sons não se distorce.
class Reamostrador {
public:
    Reamostrador(std::uint32_t entrada_hz, std::uint32_t saida_hz);

    // Escreve em `saida` e devolve quantas amostras saíram. `saida` precisa ter
    // pelo menos `maximo_de_saida(entrada.size())` posições. Não aloca memória.
    std::size_t processar(std::span<const float> entrada, std::span<float> saida) noexcept;
    std::size_t maximo_de_saida(std::size_t entrada) const noexcept;
    double atraso_ms() const noexcept { return atraso_ms_; }
    void reiniciar() noexcept;

private:
    std::uint32_t cima_;   // fator de subida (L)
    std::uint32_t baixo_;  // fator de descida (M)
    std::size_t toques_ = 1; // coeficientes por fase
    std::vector<float> coeficientes_; // [fase][toque], já em ordem de convolução
    std::vector<float> historico_;    // duas cópias seguidas, para ler sem dar a volta
    std::size_t posicao_ = 0;
    std::uint32_t fase_ = 0;
    double atraso_ms_ = 0;
};

} // namespace vozcore
