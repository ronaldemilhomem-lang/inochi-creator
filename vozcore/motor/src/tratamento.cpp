#include "tratamento.hpp"

#include <algorithm>
#include <cmath>
#include <new>
#include <numbers>

extern "C" {
#include "webrtc/common_audio/vad/include/webrtc_vad.h"
}

namespace vozcore {

FiltroDeGraves::FiltroDeGraves() noexcept {
    const double w = 2 * std::numbers::pi * 60.0 / taxa_interna;
    const double alfa = std::sin(w) / std::numbers::sqrt2;
    const double a0 = 1 + alfa;
    b0_ = b2_ = (1 + std::cos(w)) / 2 / a0;
    b1_ = -2 * b0_;
    a1_ = -2 * std::cos(w) / a0;
    a2_ = (1 - alfa) / a0;
}

void FiltroDeGraves::processar(std::span<float> amostras) noexcept {
    for (float& amostra : amostras) {
        const double x = amostra;
        const double y = b0_ * x + z1_;
        z1_ = b1_ * x - a1_ * y + z2_;
        z2_ = b2_ * x - a2_ * y;
        amostra = static_cast<float>(y);
    }
}

void DetectorDeVoz::Apagar::operator()(WebRtcVadInst* v) const noexcept { WebRtcVad_Free(v); }

DetectorDeVoz::DetectorDeVoz() {
    VadInst* v = nullptr;
    if (WebRtcVad_Create(&v) != 0) throw std::bad_alloc();
    vad_.reset(v);
    reiniciar();
}

void DetectorDeVoz::definir_rigor(int rigor) noexcept {
    if (rigor == rigor_) return;
    rigor_ = rigor;
    WebRtcVad_set_mode(vad_.get(), rigor_);
}

void DetectorDeVoz::reiniciar() noexcept {
    WebRtcVad_Init(vad_.get());
    WebRtcVad_set_mode(vad_.get(), rigor_);
    seguidos_ = espera_ = 0;
    fundo_db_ = 0;
}

bool DetectorDeVoz::processar(std::span<const float, amostras_por_quadro> quadro,
                              float rms_dbfs) noexcept {
    std::array<std::int16_t, amostras_por_quadro> pcm;
    for (std::size_t i = 0; i < pcm.size(); ++i)
        pcm[i] = static_cast<std::int16_t>(std::lrint(std::clamp(quadro[i], -1.0F, 1.0F) * 32767));
    // O fundo desce na hora e sobe 2 dB por segundo. O WebRTC VAD sozinho marcava
    // como voz boa parte do ruído de sala em gravações reais.
    fundo_db_ = std::max(-80.0F, std::min(rms_dbfs, fundo_db_ + 0.02F));
    const bool parece_voz =
        WebRtcVad_Process(vad_.get(), taxa_interna, pcm.data(), static_cast<int>(pcm.size())) == 1;
    const bool agora = parece_voz && rms_dbfs > fundo_db_ + 6;
    // Três quadros seguidos abrem (evita estalos); oito sem voz fecham.
    seguidos_ = agora ? seguidos_ + 1 : 0;
    if (seguidos_ >= 3) espera_ = 8;
    else if (!agora && espera_ > 0) --espera_;
    return espera_ > 0;
}

RedutorDeRuido::RedutorDeRuido() {
    // Raiz da janela de Hann na análise e na síntese: a soma das partes dá 1.
    for (std::size_t i = 0; i < janela; ++i)
        pesos_[i] = static_cast<float>(std::sin(std::numbers::pi * static_cast<double>(i) / janela));
    reiniciar();
}

void RedutorDeRuido::reiniciar() noexcept {
    entrada_.fill(0);
    cauda_.fill(0);
    ruido_.fill(0);
    suave_.fill(0);
    ganho_.fill(1);
    aprendidos_ = 0;
}

void RedutorDeRuido::processar(std::span<float, amostras_por_quadro> quadro, bool voz) noexcept {
    std::copy(entrada_.begin() + amostras_por_quadro, entrada_.end(), entrada_.begin());
    std::copy(quadro.begin(), quadro.end(), entrada_.begin() + amostras_por_quadro);

    std::fill(espectro_.begin(), espectro_.end(), std::complex<float>{});
    for (std::size_t i = 0; i < janela; ++i) espectro_[i] = entrada_[i] * pesos_[i];
    fft_.direta(espectro_);

    // Aprende depressa no início e devagar depois.
    const float peso = std::max(0.02F, 1.0F / static_cast<float>(aprendidos_ + 1));
    if (!voz) ++aprendidos_;
    for (std::size_t k = 0; k < faixas; ++k) {
        const float potencia = std::norm(espectro_[k]);
        if (!voz) ruido_[k] += peso * (potencia - ruido_[k]);
        // Só atua depois de 0,2 s de ruído conhecido.
        // A potência é alisada porque a de um quadro só varia muito, mesmo em
        // ruído constante; o fator 1,5 cobre o que sobra dessa variação.
        suave_[k] += 0.5F * (potencia - suave_[k]);
        const float alvo = aprendidos_ < 20 || suave_[k] <= 0
                               ? 1.0F
                               : std::max(0.25F, 1.0F - 1.5F * ruido_[k] / suave_[k]);
        // Abre na hora e fecha aos poucos, para não comer o ataque das plosivas.
        ganho_[k] = alvo > ganho_[k] ? alvo : 0.6F * ganho_[k] + 0.4F * alvo;
        espectro_[k] *= ganho_[k];
        if (k > 0 && k < 256) espectro_[512 - k] = std::conj(espectro_[k]);
    }
    fft_.inversa(espectro_);
    for (std::size_t i = 0; i < amostras_por_quadro; ++i) {
        quadro[i] = cauda_[i] + espectro_[i].real() * pesos_[i];
        cauda_[i] = espectro_[i + amostras_por_quadro].real() * pesos_[i + amostras_por_quadro];
    }
}

} // namespace vozcore
