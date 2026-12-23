#pragma once

#include "fft.hpp"
#include "reamostrador.hpp"
#include "tratamento.hpp"
#include "vozcore/vozcore.h"

#include <array>
#include <complex>
#include <cstdint>
#include <span>
#include <vector>

namespace vozcore {

struct Fundamental {
    float hz = 0;            // 0 quando não há vibração das pregas vocais
    float periodicidade = 0; // de 0 a 1
};

// YIN (de Cheveigné e Kawahara, 2002), com interpolação parabólica.
class Yin {
public:
    static constexpr std::size_t integracao = 400;                  // 25 ms
    static constexpr std::size_t atraso_maximo = taxa_interna / 60; // 60 Hz
    static constexpr std::size_t atraso_minimo = taxa_interna / 600;
    static constexpr std::size_t janela = integracao + atraso_maximo + 1;

    Fundamental estimar(std::span<const float, janela> x) noexcept;

private:
    std::array<float, atraso_maximo + 2> diferenca_{};
};

struct Formante {
    float hz = 0; // 0 quando não foi encontrado
    float largura_hz = 0;
};

// Formantes pelas raízes de um LPC de ordem 10 (método de Burg), sobre o sinal
// convertido para 11 kHz, como no Praat com teto de 5500 Hz.
class Formantes {
public:
    static constexpr std::uint32_t taxa = 11000;
    static constexpr int ordem = 10;
    static constexpr std::size_t janela = 550; // 50 ms, com as pontas atenuadas

    Formantes();
    void acumular(std::span<const float, amostras_por_quadro> quadro) noexcept;
    std::array<Formante, 3> estimar() noexcept;
    void reiniciar() noexcept;

private:
    Reamostrador reamostrador_{taxa_interna, taxa};
    std::array<float, 112> convertido_{};
    std::array<float, janela> amostras_{};
    std::array<double, janela> pesos_{};
};

// Junta todas as medidas acústicas de um quadro. Não usa rede neural.
class Analisador {
public:
    Analisador();
    // Preenche os campos de análise de `q`, que já traz nível e atividade vocal.
    void processar(std::span<const float, amostras_por_quadro> quadro, vz_quadro& q) noexcept;
    void reiniciar() noexcept;
    // Espectro de potência do último quadro (257 pontos, até 8 kHz).
    std::span<const float, 257> potencia() const noexcept { return potencia_; }

private:
    static constexpr std::size_t n_fft = 512;
    static constexpr std::size_t guardadas = 720; // cobre a janela do YIN

    void espectro(vz_quadro& q) noexcept;
    void harmonicos(vz_quadro& q) const noexcept;
    void entonacao(vz_quadro& q) noexcept;
    void duracao(vz_quadro& q) noexcept;

    std::array<float, guardadas> amostras_{};
    Fft fft_{n_fft};
    std::array<float, n_fft> pesos_{};
    std::vector<std::complex<float>> espectro_ = std::vector<std::complex<float>>(n_fft);
    std::array<float, n_fft / 2 + 1> potencia_{};
    Yin yin_;
    Formantes formantes_;
    static constexpr std::size_t n_tons = 30;
    std::array<float, n_tons> tons_{}; // semitons dos últimos 300 ms; NaN sem vozeamento
    std::size_t posicao_ = 0;
    std::uint32_t som_ = VZ_SOM_SILENCIO;
    std::uint32_t quadros_do_som_ = 0;
    std::uint32_t ultima_pausa_ = 0;
    bool ja_falou_ = false;
};

} // namespace vozcore
