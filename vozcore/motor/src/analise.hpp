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

// YIN (de Cheveigné e Kawahara, 2002), com interpolação parabólica. O som entra
// já limitado à faixa de 100 a 1000 Hz, onde ficam os harmônicos mais fortes.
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

// Formantes pelas raízes de um LPC de ordem 10 (método de Burg), que espera
// cinco ressonâncias até a metade de `taxa`. Quem tem voz grave costuma ter a
// garganta mais longa e pede 10 kHz; as outras vozes, 11 kHz. São os tetos de
// 5000 e 5500 Hz que o Praat recomenda.
class Formantes {
public:
    static constexpr int ordem = 10;

    explicit Formantes(std::uint32_t taxa);
    void acumular(std::span<const float, amostras_por_quadro> quadro) noexcept;
    std::array<Formante, 3> estimar() noexcept;
    void reiniciar() noexcept;

private:
    static constexpr std::size_t maior_janela = 550;
    std::uint32_t taxa_;
    std::size_t janela_; // 50 ms, com as pontas atenuadas
    Reamostrador reamostrador_;
    std::array<float, 112> convertido_{};
    std::array<float, maior_janela> amostras_{};
    std::array<double, maior_janela> pesos_{};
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
    float harmonicos_e_ruido(float hz) const noexcept;
    void entonacao(vz_quadro& q) noexcept;
    void duracao(vz_quadro& q) noexcept;

    std::array<float, guardadas> amostras_{};
    std::array<float, guardadas> graves_{}; // o mesmo som, só de 100 a 1000 Hz
    Filtro acima_{Filtro::Tipo::passa_altas, 100};
    Filtro abaixo_{Filtro::Tipo::passa_baixas, 1000};
    Fft fft_{n_fft};
    std::array<float, n_fft> pesos_{};
    std::vector<std::complex<float>> espectro_ = std::vector<std::complex<float>>(n_fft);
    std::array<float, n_fft / 2 + 1> potencia_{};
    Yin yin_;
    Formantes formantes_agudos_{11000};
    Formantes formantes_graves_{10000};
    float tom_medio_ = 0; // média do log2 do F0, para saber se a voz é grave
    int tons_ouvidos_ = 0;
    static constexpr std::size_t n_tons = 30;
    std::array<float, n_tons> tons_{}; // semitons dos últimos 300 ms; NaN sem vozeamento
    std::size_t posicao_ = 0;
    std::uint32_t som_ = VZ_SOM_SILENCIO;
    std::uint32_t quadros_do_som_ = 0;
    std::uint32_t ultima_pausa_ = 0;
    bool ja_falou_ = false;
};

} // namespace vozcore
