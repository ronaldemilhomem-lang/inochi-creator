#pragma once

#include "animacao.hpp"
#include "conferir.hpp"

#include <algorithm>
#include <string>
#include <string_view>

// Um personagem que anda de 10 em 10 ms, sem desenhar.
namespace teste {

using namespace pngtube;

// Uma cena com tantas imagens quantas forem pedidas; o arquivo não importa aqui.
inline std::string cena(int imagens, const std::string& resto) {
    std::string s = R"({"largura":100,"altura":100,"imagens":[)";
    for (int i = 0; i < imagens; ++i) s += (i > 0 ? "," : "") + std::string(R"({"arquivo":"x","largura":10,"altura":10})");
    return s + "]," + resto + "}";
}

struct Ensaio {
    Animador a;
    vp_voz voz{};
    std::uint64_t agora = 0;

    explicit Ensaio(const std::string& json) {
        auto c = Cena::ler(json);
        CONFERIR(c != nullptr);
        a.trocar_cena(c);
        voz.ativa = 1;
    }
    void falar(bool sim, float volume = -20) {
        voz.falando = sim ? 1 : 0;
        voz.volume_dbfs = sim ? volume : -90;
    }
    const Quadro& passar(std::uint64_t ms) {
        for (std::uint64_t t = 0; t < ms; t += 10) a.avancar(voz, agora += 10);
        return a.quadro();
    }
    void quadro_de_voz(const char* som, float confianca, float volume = -20, float hz = 150) {
        vp_evento e{};
        e.tipo = VP_QUADRO;
        e.voz = volume > -80 ? 1 : 0;
        e.volume_dbfs = volume;
        e.frequencia_hz = hz;
        e.confianca = confianca;
        const std::string_view s(som);
        std::copy(s.begin(), s.end(), e.som);
        a.receber(e, agora);
        passar(10);
    }
    void palavra(std::uint32_t n, float confianca = 0.9F, bool sozinha = false, bool fraca = false) {
        vp_evento e{};
        e.tipo = VP_PALAVRA;
        e.palavra = n;
        e.silencio = sozinha ? 1 : 0;
        e.confianca = confianca;
        e.rejeitado = fraca ? 1 : 0;
        a.receber(e, agora);
        passar(10);
    }
    int imagem(std::size_t i = 0) const { return a.quadro().itens.size() > i ? a.quadro().itens[i].a.imagem : -1; }
};

} // namespace teste
