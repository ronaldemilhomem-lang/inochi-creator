#include "fft.hpp"

#include <cmath>
#include <numbers>
#include <utility>

namespace vozcore {

Fft::Fft(std::size_t tamanho) : tamanho_(tamanho), giros_(tamanho / 2), trocas_(tamanho) {
    for (std::size_t i = 0; i < giros_.size(); ++i) {
        const double angulo =
            -2 * std::numbers::pi * static_cast<double>(i) / static_cast<double>(tamanho);
        giros_[i] = {static_cast<float>(std::cos(angulo)), static_cast<float>(std::sin(angulo))};
    }
    for (std::size_t i = 1; i < tamanho; ++i)
        trocas_[i] = trocas_[i / 2] / 2 + (i % 2 == 1 ? tamanho / 2 : 0);
}

void Fft::direta(std::span<std::complex<float>> dados) const noexcept {
    for (std::size_t i = 0; i < tamanho_; ++i)
        if (i < trocas_[i]) std::swap(dados[i], dados[trocas_[i]]);
    for (std::size_t metade = 1; metade < tamanho_; metade *= 2) {
        const std::size_t passo = tamanho_ / (2 * metade);
        for (std::size_t inicio = 0; inicio < tamanho_; inicio += 2 * metade) {
            for (std::size_t k = 0; k < metade; ++k) {
                const auto g = giros_[k * passo];
                const auto b = dados[inicio + k + metade];
                // Conta escrita por extenso: o operador * de complex testa NaN e é lento.
                const std::complex<float> t{b.real() * g.real() - b.imag() * g.imag(),
                                            b.real() * g.imag() + b.imag() * g.real()};
                const auto a = dados[inicio + k];
                dados[inicio + k] = a + t;
                dados[inicio + k + metade] = a - t;
            }
        }
    }
}

void Fft::inversa(std::span<std::complex<float>> dados) const noexcept {
    for (auto& v : dados) v = std::conj(v);
    direta(dados);
    const float escala = 1.0F / static_cast<float>(tamanho_);
    for (auto& v : dados) v = std::conj(v) * escala;
}

} // namespace vozcore
