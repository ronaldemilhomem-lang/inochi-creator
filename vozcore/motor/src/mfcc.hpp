#pragma once

#include <array>
#include <complex>
#include <cstddef>
#include <span>
#include <vector>

namespace vozcore {

inline constexpr std::size_t n_mfcc = 13;
using Mfcc = std::array<float, n_mfcc>;

// 13 coeficientes mel-cepstrais (com c0) a partir do espectro de potência de
// 512 pontos já calculado pelo analisador.
class ExtratorMfcc {
public:
    ExtratorMfcc();
    Mfcc extrair(std::span<const float, 257> potencia) const noexcept;

private:
    static constexpr std::size_t faixas = 26;
    std::vector<std::array<float, 257>> filtros_;
    std::array<std::array<float, faixas>, n_mfcc> dct_{};
};

} // namespace vozcore
