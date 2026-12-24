#include "fft.hpp"

#include "lote.hpp"

#include <cmath>
#include <numbers>
#include <utility>

namespace vozcore {

Fft::Fft(std::size_t tamanho) : tamanho_(tamanho), giros_(tamanho), trocas_(tamanho) {
    for (std::size_t metade = 1; metade < tamanho; metade *= 2) {
        for (std::size_t k = 0; k < metade; ++k) {
            const double angulo = -std::numbers::pi * static_cast<double>(k) / static_cast<double>(metade);
            giros_[metade + k] = {static_cast<float>(std::cos(angulo)), static_cast<float>(std::sin(angulo))};
        }
    }
    for (std::size_t i = 1; i < tamanho; ++i)
        trocas_[i] = trocas_[i / 2] / 2 + (i % 2 == 1 ? tamanho / 2 : 0);
}

void Fft::direta(std::span<std::complex<float>> dados) const noexcept {
    for (std::size_t i = 0; i < tamanho_; ++i)
        if (i < trocas_[i]) std::swap(dados[i], dados[trocas_[i]]);
    for (std::size_t metade = 1; metade < tamanho_; metade *= 2) {
        const auto* giros = giros_.data() + metade;
        for (std::size_t inicio = 0; inicio < tamanho_; inicio += 2 * metade) {
            auto* a = dados.data() + inicio;
            auto* b = a + metade;
            std::size_t k = 0;
#if defined(VOZCORE_SSE2)
            // Dois números complexos de cada vez.
            const __m128 troca_sinal = _mm_setr_ps(-0.0F, 0.0F, -0.0F, 0.0F);
            for (; k + 2 <= metade; k += 2) {
                const __m128 g = _mm_loadu_ps(reinterpret_cast<const float*>(giros + k));
                const __m128 y = _mm_loadu_ps(reinterpret_cast<const float*>(b + k));
                const __m128 x = _mm_loadu_ps(reinterpret_cast<const float*>(a + k));
                const __m128 reais = _mm_mul_ps(y, _mm_shuffle_ps(g, g, _MM_SHUFFLE(2, 2, 0, 0)));
                const __m128 cruzados = _mm_mul_ps(_mm_shuffle_ps(y, y, _MM_SHUFFLE(2, 3, 0, 1)),
                                                   _mm_shuffle_ps(g, g, _MM_SHUFFLE(3, 3, 1, 1)));
                const __m128 t = _mm_add_ps(reais, _mm_xor_ps(cruzados, troca_sinal));
                _mm_storeu_ps(reinterpret_cast<float*>(a + k), _mm_add_ps(x, t));
                _mm_storeu_ps(reinterpret_cast<float*>(b + k), _mm_sub_ps(x, t));
            }
#endif
            for (; k < metade; ++k) {
                // Conta escrita por extenso: o operador * de complex testa NaN e é lento.
                const auto g = giros[k];
                const std::complex<float> t{b[k].real() * g.real() - b[k].imag() * g.imag(),
                                            b[k].real() * g.imag() + b[k].imag() * g.real()};
                b[k] = a[k] - t;
                a[k] += t;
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
