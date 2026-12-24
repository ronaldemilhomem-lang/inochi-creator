#include "mfcc.hpp"

#include <algorithm>
#include <cmath>
#include <numbers>

namespace vozcore {

ExtratorMfcc::ExtratorMfcc() : filtros_(faixas) {
    const auto mel = [](double hz) { return 2595 * std::log10(1 + hz / 700); };
    const double inicio = mel(80);
    const double fim = mel(7600);
    const auto borda = [&](std::size_t i) {
        const double m = inicio + (fim - inicio) * static_cast<double>(i) / (faixas + 1);
        return 700 * (std::pow(10.0, m / 2595) - 1) / (16000.0 / 512);
    };
    for (std::size_t f = 0; f < faixas; ++f) {
        const double a = borda(f);
        const double b = borda(f + 1);
        const double c = borda(f + 2);
        for (std::size_t k = 0; k < 257; ++k) {
            const auto x = static_cast<double>(k);
            const double w = std::min((x - a) / (b - a), (c - x) / (c - b));
            filtros_[f][k] = static_cast<float>(std::max(0.0, w));
        }
    }
    for (std::size_t i = 0; i < n_mfcc; ++i) {
        // O "lifter" de 22 deixa os coeficientes em escala parecida.
        const double l = 1 + 11 * std::sin(std::numbers::pi * static_cast<double>(i) / 22);
        for (std::size_t f = 0; f < faixas; ++f)
            dct_[i][f] = static_cast<float>(l * std::sqrt(2.0 / faixas) *
                                            std::cos(std::numbers::pi * static_cast<double>(i) * (static_cast<double>(f) + 0.5) / faixas));
    }
}

Mfcc ExtratorMfcc::extrair(std::span<const float, 257> potencia) const noexcept {
    std::array<float, faixas> logs;
    for (std::size_t f = 0; f < faixas; ++f) {
        float soma = 1e-10F;
        for (std::size_t k = 0; k < 257; ++k) soma += filtros_[f][k] * potencia[k];
        logs[f] = std::log(soma);
    }
    Mfcc saida{};
    for (std::size_t i = 0; i < n_mfcc; ++i)
        for (std::size_t f = 0; f < faixas; ++f) saida[i] += dct_[i][f] * logs[f];
    return saida;
}

} // namespace vozcore
