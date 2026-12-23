#include "voz.hpp"

#include "pesos_da_voz.hpp"

#include <algorithm>
#include <cmath>
#include <numbers>

namespace vozcore {
namespace {

// 100, 300, 600, 1000, 1600, 2400, 3600, 5200 e 7600 Hz.
constexpr std::array<std::size_t, DetectorDeVoz::faixas + 1> bordas{3, 10, 19, 32, 51, 77, 115, 166, 243};

} // namespace

DetectorDeVoz::DetectorDeVoz() {
    for (std::size_t i = 0; i < n_fft; ++i) {
        pesos_[i] = static_cast<float>(0.5 - 0.5 * std::cos(2 * std::numbers::pi * static_cast<double>(i) / n_fft));
        trabalho_[i] = pesos_[i];
    }
    fft_.direta(trabalho_);
    for (auto& v : trabalho_) v = std::norm(v);
    fft_.inversa(trabalho_);
    for (std::size_t i = 0; i < n_repeticao; ++i) janela_repetida_[i] = trabalho_[2 * i].real() / trabalho_[0].real();
    reiniciar();
}

void DetectorDeVoz::reiniciar() noexcept {
    amostras_.fill(0);
    medidas_.fill(0);
    conhece_fundo_ = false;
    mudo_ = true;
    repete_ = 0;
    seguidos_ = espera_ = 0;
}

void DetectorDeVoz::atualizar_fundo(const std::array<float, faixas>& db) noexcept {
    if (mudo_) {
        // Depois de um silêncio digital (botão de mudo), o fundo é o que já se
        // conhecia ou o som deste instante, o que for menor.
        suave_ = db;
        for (std::size_t k = 0; k < faixas; ++k) fundo_[k] = conhece_fundo_ ? std::min(fundo_[k], db[k]) : db[k];
        conhece_fundo_ = true;
        mudo_ = false;
    }
    // O fundo desce depressa e sobe devagar: 6 dB por segundo, ou 2 quando o som
    // se repete como uma vogal, para uma nota longa não virar fundo.
    const float subida = repete_ > 0.5F ? 0.02F : 0.06F;
    for (std::size_t k = 0; k < faixas; ++k) {
        suave_[k] += 0.4F * (db[k] - suave_[k]);
        const float falta = suave_[k] - fundo_[k];
        fundo_[k] = std::max(-100.0F, fundo_[k] + (falta < 0 ? 0.3F * falta : std::min(falta, subida)));
    }
}

void DetectorDeVoz::medir() noexcept {
    for (std::size_t i = 0; i < n_fft; ++i) trabalho_[i] = amostras_[i] * pesos_[i];
    fft_.direta(trabalho_);
    std::array<float, faixas> db;
    for (std::size_t k = 0; k < potencia_.size(); ++k) potencia_[k] = std::norm(trabalho_[k]) / (128.0F * 128.0F);
    for (std::size_t f = 0; f < faixas; ++f) {
        float soma = 1e-12F;
        for (std::size_t k = bordas[f]; k < bordas[f + 1]; ++k) soma += potencia_[k];
        db[f] = 10 * std::log10(soma);
    }

    atualizar_fundo(db);

    std::array<float, faixas> relacao;
    float media = 0;
    float maior = 0;
    for (std::size_t f = 0; f < faixas; ++f) {
        relacao[f] = std::clamp(db[f] - fundo_[f], 0.0F, 30.0F);
        const float s = std::clamp(suave_[f] - fundo_[f], 0.0F, 30.0F) / 10;
        medidas_[f] = relacao[f] / 10;
        medidas_[faixas + f] = s;
        medidas_[2 * faixas + f] = std::sqrt(s);
        medidas_[3 * faixas + f] = s * s / 2;
        media += s / faixas;
        maior = std::max(maior, s);
    }

    // Quanto o som se repete, de 81 a 444 Hz, pela autocorrelação até 1500 Hz:
    // com o ruído de fundo descontado de cada faixa e sem descontar. O resultado
    // de cada conta é real, então as duas cabem em uma FFT só.
    const auto metade = std::span(trabalho_).first<n_repeticao>();
    std::fill(metade.begin(), metade.end(), std::complex<float>{});
    for (std::size_t f = 0, k = 2; k < 48; ++k) {
        while (k >= bordas[f + 1]) ++f;
        const float s = std::pow(10.0F, relacao[f] / 10);
        const float p = potencia_[k];
        metade[k] = metade[n_repeticao - k] = {k < bordas[0] ? 0.0F : p * std::max(s - 1.5F, 0.0F) / s, p};
    }
    fft_da_repeticao_.direta(metade);
    const auto energia = metade[0];
    float limpo = 0;
    repete_ = 0;
    for (std::size_t i = 18; i < 100; ++i) {
        if (energia.real() > 1e-13F) limpo = std::max(limpo, metade[i].real() / energia.real() / janela_repetida_[i]);
        if (energia.imag() > 1e-13F) repete_ = std::max(repete_, metade[i].imag() / energia.imag() / janela_repetida_[i]);
    }
    limpo = std::min(limpo, 1.0F);
    repete_ = std::min(repete_, 1.0F);
    const std::size_t i = 4 * faixas;
    medidas_[i] = limpo;
    medidas_[i + 1] = repete_;
    medidas_[i + 2] = limpo * limpo;
    medidas_[i + 3] = repete_ * repete_;
    medidas_[i + 4] = limpo * media;
    medidas_[i + 5] = maior;
}

bool DetectorDeVoz::processar(std::span<const float, amostras_por_quadro> quadro, float rms_dbfs) noexcept {
    std::copy(amostras_.begin() + amostras_por_quadro, amostras_.end(), amostras_.begin());
    std::copy(quadro.begin(), quadro.end(), amostras_.end() - amostras_por_quadro);
    float pontos = -10;
    if (rms_dbfs < -95) {
        mudo_ = true;
    } else {
        medir();
        pontos = pesos_da_voz[n_medidas];
        for (std::size_t i = 0; i < n_medidas; ++i) pontos += pesos_da_voz[i] * medidas_[i];
    }
    // Três quadros seguidos abrem (evita estalos) e oito sem voz fecham. Já
    // aberto, basta um pouco menos de certeza para continuar.
    static constexpr std::array<float, 4> limites{-0.5F, 0.0F, 0.5F, 1.5F};
    const float limite = limites[static_cast<std::size_t>(rigor_)] - (espera_ > 0 ? 1.0F : 0.0F);
    const bool agora = pontos > limite;
    seguidos_ = agora ? seguidos_ + 1 : 0;
    if (seguidos_ >= 3 || (agora && espera_ > 0)) espera_ = 8;
    else if (espera_ > 0) --espera_;
    return espera_ > 0;
}

} // namespace vozcore
