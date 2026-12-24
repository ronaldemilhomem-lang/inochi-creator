#pragma once

#include <algorithm>
#include <cmath>
#include <cstddef>
#include <vector>

namespace vozcore {

// Junta os canais em um só. A média serve à maioria dos microfones, mas perde volume
// quando só uma entrada da placa tem microfone, e chega a zero quando um canal é o
// outro invertido. Nesses casos fica só o canal mais forte.
class Canais {
public:
    Canais(std::size_t canais, unsigned taxa_hz)
        : canais_(canais), energia_(canais), suave_(1.0F / (0.5F * static_cast<float>(taxa_hz))),
          passo_(1.0F / (0.02F * static_cast<float>(taxa_hz))) {}

    // `quadro` tem uma amostra de cada canal.
    float juntar(const float* quadro) noexcept {
        float soma = 0;
        for (std::size_t c = 0; c < canais_; ++c) {
            const float x = std::isfinite(quadro[c]) ? quadro[c] : 0.0F;
            soma += x;
            energia_[c] += suave_ * (x * x - energia_[c]);
        }
        const float media = soma / static_cast<float>(canais_);
        if (canais_ == 1) return media;
        energia_media_ += suave_ * (media * media - energia_media_);
        if (++contagem_ == 256) decidir();
        // A troca é gradual, para não fazer um estalo.
        mistura_ = so_um_ ? std::min(mistura_ + passo_, 1.0F) : std::max(mistura_ - passo_, 0.0F);
        const float um = std::isfinite(quadro[forte_]) ? quadro[forte_] : 0.0F;
        return media + mistura_ * (um - media);
    }

private:
    void decidir() noexcept {
        contagem_ = 0;
        const auto maior = static_cast<std::size_t>(std::max_element(energia_.begin(), energia_.end()) - energia_.begin());
        if (energia_[maior] < 1e-7F) return; // -70 dBFS: em silêncio não dá para saber
        // Dois canais iguais empatam; ruído diferente em cada um deixa a média 3 dB abaixo.
        const float fracao = energia_media_ / energia_[maior];
        if (so_um_ ? fracao > 0.5F : fracao < 0.35F) so_um_ = !so_um_;
        if (mistura_ == 0.0F || energia_[maior] > 4 * energia_[forte_]) forte_ = maior;
    }

    std::size_t canais_;
    std::vector<float> energia_;
    float energia_media_ = 0;
    float suave_;
    float passo_;
    float mistura_ = 0;
    std::size_t forte_ = 0;
    unsigned contagem_ = 0;
    bool so_um_ = false;
};

} // namespace vozcore
