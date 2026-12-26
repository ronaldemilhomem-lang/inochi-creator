#include "voz.hpp"

#include <algorithm>
#include <cmath>
#include <cstring>

namespace pngtube {
namespace {

float limpo(float x, float menor, float maior, float padrao) noexcept {
    return std::isfinite(x) ? std::clamp(x, menor, maior) : padrao;
}

// Quem chama pode ter esquecido o zero do fim.
void copiar(char (&para)[12], const char (&de)[12]) noexcept {
    std::memcpy(para, de, sizeof para);
    para[sizeof para - 1] = 0;
}

} // namespace

void Voz::receber(const vp_evento& e, std::uint64_t agora) noexcept {
    switch (e.tipo) {
    case VP_QUADRO: {
        ++v_.quadros;
        ultimo_quadro_ = agora;
        const std::uint32_t falando = e.voz != 0 ? 1U : 0U;
        if (falando != v_.falando || v_.ativa == 0) mudou_ = agora;
        v_.ativa = 1;
        v_.falando = falando;
        v_.silencio = e.silencio != 0 ? 1U : 0U;
        v_.volume_dbfs = limpo(e.volume_dbfs, -120, 20, -120);
        v_.frequencia_hz = limpo(e.frequencia_hz, 0, 2000, 0);
        v_.inclinacao_st_s = limpo(e.inclinacao_st_s, -1000, 1000, 0);
        v_.entonacao = e.entonacao <= VP_ENTONACAO_SUBINDO ? e.entonacao : 0U;
        copiar(v_.som, e.som);
        break;
    }
    case VP_FONEMA:
        ++v_.fonemas;
        if (e.rejeitado != 0) break; // o motor não confia: nada muda
        copiar(v_.som_confirmado, e.som);
        v_.confianca_do_som = limpo(e.confianca, 0, 1, 0);
        break;
    case VP_PALAVRA:
        ++v_.palavras;
        if (e.rejeitado != 0) break; // só um palpite: os comandos decidem se serve
        v_.palavra = e.palavra;
        v_.confianca_da_palavra = limpo(e.confianca, 0, 1, 0);
        break;
    default: // de uma versão mais nova de quem chama
        break;
    }
}

void Voz::avancar(std::uint64_t agora) noexcept {
    if (v_.ativa != 0 && agora - ultimo_quadro_ > parada_ms) calar(agora);
    const auto passou = static_cast<std::uint32_t>(std::min<std::uint64_t>(agora - mudou_, UINT32_MAX));
    v_.fala_ms = v_.falando != 0 ? passou : 0;
    v_.calado_ms = v_.falando != 0 ? 0 : passou;
}

// Sem isto, encerrar o microfone no meio de uma palavra deixaria a boca aberta.
void Voz::calar(std::uint64_t agora) noexcept {
    if (v_.falando != 0) mudou_ = agora;
    v_.ativa = v_.falando = v_.silencio = v_.entonacao = 0;
    v_.volume_dbfs = -120;
    v_.frequencia_hz = v_.inclinacao_st_s = 0;
    v_.som[0] = 0;
}

} // namespace pngtube
