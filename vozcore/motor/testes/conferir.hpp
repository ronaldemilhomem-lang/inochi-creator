#pragma once

#include <cmath>
#include <cstdio>
#include <numbers>
#include <vector>

inline int falhas = 0;

inline void conferir(bool certo, const char* texto, const char* arquivo, int linha) {
    if (certo) return;
    ++falhas;
    std::printf("FALHOU %s:%d: %s\n", arquivo, linha, texto);
}
#define CONFERIR(x) conferir((x), #x, __FILE__, __LINE__)

inline bool perto(double a, double b, double tolerancia) { return std::abs(a - b) <= tolerancia; }

inline std::vector<float> seno(std::size_t n, double hz, double taxa, double amplitude) {
    std::vector<float> v(n);
    for (std::size_t i = 0; i < n; ++i)
        v[i] = static_cast<float>(
            amplitude * std::sin(2 * std::numbers::pi * hz * static_cast<double>(i) / taxa));
    return v;
}

inline double rms_db(const std::vector<float>& v, std::size_t inicio) {
    double soma = 0;
    for (std::size_t i = inicio; i < v.size(); ++i) soma += static_cast<double>(v[i]) * v[i];
    return 10 * std::log10(soma / static_cast<double>(v.size() - inicio) + 1e-20);
}
