#pragma once

#include "fft.hpp"

#include <array>
#include <complex>
#include <cstddef>
#include <cstdint>
#include <memory>
#include <span>
#include <vector>

struct WebRtcVadInst;

namespace vozcore {

inline constexpr std::uint32_t taxa_interna = 16000;
inline constexpr std::size_t amostras_por_quadro = 160;

using Quadro = std::array<float, amostras_por_quadro>;

// Passa-altas de Butterworth de 2ª ordem em 60 Hz: tira zumbido e vento sem
// alcançar a frequência fundamental da voz.
class FiltroDeGraves {
public:
    FiltroDeGraves() noexcept;
    void processar(std::span<float> amostras) noexcept;
    void reiniciar() noexcept { z1_ = z2_ = 0; }

private:
    double b0_, b1_, b2_, a1_, a2_;
    double z1_ = 0, z2_ = 0;
};

// Atividade vocal: WebRTC VAD em quadros de 10 ms, confirmado pela distância
// até o ruído de fundo, com uma espera curta para não cortar o fim das palavras.
class DetectorDeVoz {
public:
    DetectorDeVoz();
    bool processar(std::span<const float, amostras_por_quadro> quadro, float rms_dbfs) noexcept;
    void definir_rigor(int rigor) noexcept;
    void reiniciar() noexcept;

private:
    struct Apagar { void operator()(WebRtcVadInst* v) const noexcept; };
    std::unique_ptr<WebRtcVadInst, Apagar> vad_;
    int rigor_ = 2;
    int seguidos_ = 0;
    int espera_ = 0;
    float fundo_db_ = 0;
};

// Redução de ruído constante por ganho de Wiener. O ruído só é aprendido fora
// da voz, e nenhuma faixa perde mais de 12 dB, para manter consoantes fracas.
// Acrescenta um quadro (10 ms) de atraso.
class RedutorDeRuido {
public:
    RedutorDeRuido();
    void processar(std::span<float, amostras_por_quadro> quadro, bool voz) noexcept;
    void reiniciar() noexcept;

private:
    static constexpr std::size_t janela = 2 * amostras_por_quadro;
    static constexpr std::size_t faixas = 257;
    Fft fft_{512};
    std::array<float, janela> pesos_{};
    std::array<float, janela> entrada_{};
    std::array<float, amostras_por_quadro> cauda_{};
    std::array<float, faixas> ruido_{};
    std::array<float, faixas> suave_{};
    std::array<float, faixas> ganho_{};
    std::vector<std::complex<float>> espectro_ = std::vector<std::complex<float>>(512);
    int aprendidos_ = 0;
};

} // namespace vozcore
