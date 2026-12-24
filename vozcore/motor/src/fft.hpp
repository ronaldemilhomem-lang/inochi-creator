#pragma once

#include <complex>
#include <cstddef>
#include <span>
#include <vector>

namespace vozcore {

// FFT de base 2, no lugar, com tabelas calculadas uma única vez.
class Fft {
public:
    explicit Fft(std::size_t tamanho); // potência de 2

    void direta(std::span<std::complex<float>> dados) const noexcept;
    void inversa(std::span<std::complex<float>> dados) const noexcept; // já dividida por N
    std::size_t tamanho() const noexcept { return tamanho_; }

private:
    std::size_t tamanho_;
    std::vector<std::complex<float>> giros_; // os de cada passo, um passo depois do outro
    std::vector<std::size_t> trocas_;
};

} // namespace vozcore
