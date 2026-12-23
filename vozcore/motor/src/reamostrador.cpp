#include "reamostrador.hpp"

#include <algorithm>
#include <cmath>
#include <numbers>
#include <numeric>

namespace vozcore {
namespace {

// Função de Bessel modificada de ordem zero, usada pela janela de Kaiser.
// Escrita à mão porque nem toda biblioteca padrão traz std::cyl_bessel_i.
double bessel_i0(double x) {
    double soma = 1;
    double termo = 1;
    for (int k = 1; k < 60; ++k) {
        termo *= (x / (2 * k)) * (x / (2 * k));
        soma += termo;
    }
    return soma;
}

} // namespace

Reamostrador::Reamostrador(std::uint32_t entrada_hz, std::uint32_t saida_hz) {
    const auto divisor = std::gcd(entrada_hz, saida_hz);
    cima_ = saida_hz / divisor;
    baixo_ = entrada_hz / divisor;
    if (cima_ == baixo_) return;

    const double menor = std::min(entrada_hz, saida_hz);
    const double corte = 0.94 * menor / 2; // Hz
    // 32 cruzamentos por zero de cada lado, medidos na menor das duas taxas.
    const auto metade = static_cast<std::size_t>(std::ceil(32.0 * entrada_hz / menor));
    toques_ = 2 * metade;
    coeficientes_.resize(static_cast<std::size_t>(cima_) * toques_);
    historico_.assign(2 * toques_, 0.0F);
    atraso_ms_ = 1000.0 * static_cast<double>(metade) / entrada_hz;

    constexpr double beta = 8.0;
    const double norma = bessel_i0(beta);
    for (std::uint32_t fase = 0; fase < cima_; ++fase) {
        double soma = 0;
        std::vector<double> linha(toques_);
        for (std::size_t i = 0; i < toques_; ++i) {
            // Distância, em amostras de entrada, entre o toque i e o instante de saída.
            const double t = static_cast<double>(metade) - 1 - static_cast<double>(i) +
                             static_cast<double>(fase) / cima_;
            const double x = 2 * std::numbers::pi * corte * t / entrada_hz;
            const double seno_cardinal = std::abs(x) < 1e-12 ? 1.0 : std::sin(x) / x;
            const double u = t / static_cast<double>(metade);
            const double janela =
                std::abs(u) >= 1 ? 0.0 : bessel_i0(beta * std::sqrt(1 - u * u)) / norma;
            linha[i] = seno_cardinal * janela;
            soma += linha[i];
        }
        for (std::size_t i = 0; i < toques_; ++i)
            coeficientes_[fase * toques_ + i] = static_cast<float>(linha[i] / soma);
    }
}

std::size_t Reamostrador::maximo_de_saida(std::size_t entrada) const noexcept {
    return entrada * cima_ / baixo_ + 1;
}

void Reamostrador::reiniciar() noexcept {
    std::fill(historico_.begin(), historico_.end(), 0.0F);
    posicao_ = 0;
    fase_ = 0;
}

std::size_t Reamostrador::processar(std::span<const float> entrada,
                                    std::span<float> saida) noexcept {
    if (cima_ == baixo_) {
        std::copy(entrada.begin(), entrada.end(), saida.begin());
        return entrada.size();
    }
    std::size_t n = 0;
    for (const float amostra : entrada) {
        historico_[posicao_] = amostra;
        historico_[posicao_ + toques_] = amostra;
        posicao_ = (posicao_ + 1) % toques_;
        while (fase_ < cima_) {
            const float* h = historico_.data() + posicao_;
            const float* c = coeficientes_.data() + static_cast<std::size_t>(fase_) * toques_;
            float soma = 0;
            for (std::size_t i = 0; i < toques_; ++i) soma += h[i] * c[i];
            saida[n++] = soma;
            fase_ += baixo_;
        }
        fase_ -= cima_;
    }
    return n;
}

} // namespace vozcore
