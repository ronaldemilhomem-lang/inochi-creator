#pragma once

#include <cstddef>

#if defined(_M_X64) || defined(__x86_64__)
#include <emmintrin.h>
#define VOZCORE_SSE2 1
#endif

// Somas longas de float, quatro de cada vez. O compilador não faz isso sozinho,
// porque muda a ordem das somas (e o último bit do resultado). Todo processador
// de 64 bits tem SSE2, então não é preciso escolher em tempo de execução.
namespace vozcore {

#if defined(VOZCORE_SSE2)
inline float somar_lote(__m128 v) noexcept {
    v = _mm_add_ps(v, _mm_movehl_ps(v, v));
    return _mm_cvtss_f32(_mm_add_ss(v, _mm_shuffle_ps(v, v, 1)));
}
#endif

// Soma de (a - b)².
inline float distancia2(const float* a, const float* b, std::size_t n) noexcept {
    std::size_t i = 0;
    float soma = 0;
#if defined(VOZCORE_SSE2)
    __m128 s0 = _mm_setzero_ps();
    __m128 s1 = _mm_setzero_ps();
    for (; i + 8 <= n; i += 8) {
        const __m128 d0 = _mm_sub_ps(_mm_loadu_ps(a + i), _mm_loadu_ps(b + i));
        const __m128 d1 = _mm_sub_ps(_mm_loadu_ps(a + i + 4), _mm_loadu_ps(b + i + 4));
        s0 = _mm_add_ps(s0, _mm_mul_ps(d0, d0));
        s1 = _mm_add_ps(s1, _mm_mul_ps(d1, d1));
    }
    soma = somar_lote(_mm_add_ps(s0, s1));
#endif
    for (; i < n; ++i) soma += (a[i] - b[i]) * (a[i] - b[i]);
    return soma;
}

// Soma de (a - b)² · peso.
inline float distancia2(const float* a, const float* b, const float* peso, std::size_t n) noexcept {
    std::size_t i = 0;
    float soma = 0;
#if defined(VOZCORE_SSE2)
    __m128 s = _mm_setzero_ps();
    for (; i + 4 <= n; i += 4) {
        const __m128 d = _mm_sub_ps(_mm_loadu_ps(a + i), _mm_loadu_ps(b + i));
        s = _mm_add_ps(s, _mm_mul_ps(_mm_mul_ps(d, d), _mm_loadu_ps(peso + i)));
    }
    soma = somar_lote(s);
#endif
    for (; i < n; ++i) soma += (a[i] - b[i]) * (a[i] - b[i]) * peso[i];
    return soma;
}

// Soma de a · b.
inline float produto(const float* a, const float* b, std::size_t n) noexcept {
    std::size_t i = 0;
    float soma = 0;
#if defined(VOZCORE_SSE2)
    __m128 s = _mm_setzero_ps();
    for (; i + 4 <= n; i += 4) s = _mm_add_ps(s, _mm_mul_ps(_mm_loadu_ps(a + i), _mm_loadu_ps(b + i)));
    soma = somar_lote(s);
#endif
    for (; i < n; ++i) soma += a[i] * b[i];
    return soma;
}

} // namespace vozcore
