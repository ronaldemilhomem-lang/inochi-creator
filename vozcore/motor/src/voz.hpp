#pragma once

#include "fft.hpp"
#include "tratamento.hpp"

#include <array>
#include <complex>
#include <span>
#include <vector>

namespace vozcore {

// Decide quando há voz. Compara o volume de oito faixas do som com o ruído de
// fundo de cada uma e mede quanto o som se repete, como fazem as vogais. Uma
// regressão logística junta tudo (treinamento/treinar_voz.py). Como as medidas
// são relativas ao fundo, o volume do microfone não muda a decisão.
class DetectorDeVoz {
public:
    static constexpr std::size_t faixas = 8;
    static constexpr std::size_t n_medidas = 4 * faixas + 6;
    using Medidas = std::array<float, n_medidas>;

    DetectorDeVoz();
    bool processar(std::span<const float, amostras_por_quadro> quadro, float rms_dbfs) noexcept;
    // De 0 (aceita quase tudo) a 3 (só o que é voz com certeza).
    void definir_rigor(int rigor) noexcept { rigor_ = rigor; }
    void reiniciar() noexcept;
    const Medidas& medidas() const noexcept { return medidas_; }

private:
    static constexpr std::size_t n_fft = 512;
    static constexpr std::size_t n_repeticao = 256; // a 8 kHz

    void medir() noexcept;
    void atualizar_fundo(const std::array<float, faixas>& db) noexcept;

    Fft fft_{n_fft};
    Fft fft_da_repeticao_{n_repeticao};
    std::array<float, n_fft> amostras_{};
    std::array<float, n_fft> pesos_{};
    std::array<float, n_repeticao> janela_repetida_{}; // autocorrelação da própria janela
    std::vector<std::complex<float>> trabalho_ = std::vector<std::complex<float>>(n_fft);
    std::array<float, n_fft / 2 + 1> potencia_{};
    std::array<float, faixas> suave_{};
    std::array<float, faixas> fundo_{};
    Medidas medidas_{};
    bool conhece_fundo_ = false;
    bool mudo_ = true;
    float repete_ = 0; // do quadro anterior
    int rigor_ = 2;
    int seguidos_ = 0;
    int espera_ = 0;
};

} // namespace vozcore
