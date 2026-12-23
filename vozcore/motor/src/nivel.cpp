#include "nivel.hpp"

#include <algorithm>
#include <cmath>

namespace vozcore {
namespace {

float para_dbfs(double amplitude) noexcept {
    if (amplitude <= 1e-6) return piso_dbfs;
    return static_cast<float>(20.0 * std::log10(amplitude));
}

} // namespace

Nivel medir_nivel(std::span<const float> bloco) noexcept {
    Nivel nivel;
    double soma = 0.0;
    double pico = 0.0;
    for (const float amostra : bloco) {
        if (!std::isfinite(amostra)) {
            ++nivel.invalidas;
            continue;
        }
        const double valor = std::abs(static_cast<double>(amostra));
        soma += valor * valor;
        pico = std::max(pico, valor);
    }
    if (!bloco.empty()) nivel.rms_dbfs = para_dbfs(std::sqrt(soma / static_cast<double>(bloco.size())));
    nivel.pico_dbfs = para_dbfs(pico);
    nivel.saturou = pico >= 1.0;
    return nivel;
}

} // namespace vozcore
