#pragma once

#include "analise.hpp"
#include "mfcc.hpp"
#include "nivel.hpp"
#include "reconhecedor.hpp"
#include "tratamento.hpp"
#include "voz.hpp"
#include "wav.hpp"

#include <algorithm>
#include <istream>
#include <optional>
#include <string>
#include <type_traits>

namespace vozcore {

inline std::string pasta(const std::string& arquivo) { return arquivo.substr(0, arquivo.find_last_of("/\\") + 1); }

// Passa um arquivo pelo mesmo caminho da captura e entrega cada quadro pontuado.
// `continua` mantém o que já se sabe do microfone, como em uma captura sem pausa.
template <typename F>
bool passar(const std::string& arquivo, Reconhecedor& r, F quadro, bool continua = false) {
    static const ExtratorMfcc mfcc;
    std::vector<float> x;
    std::uint32_t taxa = 0;
    if (!ler_wav(arquivo, x, taxa) || taxa != taxa_interna) return false;
    x.resize(x.size() + 8000); // meio segundo a mais, para a última palavra ser confirmada
    FiltroDeGraves graves;
    DetectorDeVoz voz;
    Analisador analisador;
    const auto media = r.media();
    const auto vistos = r.vistos();
    r.reiniciar();
    if (continua) r.usar_media(media, vistos);
    for (std::size_t i = 0; i + amostras_por_quadro <= x.size(); i += amostras_por_quadro) {
        Quadro q;
        std::copy_n(x.begin() + static_cast<std::ptrdiff_t>(i), q.size(), q.begin());
        graves.processar(q);
        vz_quadro v{};
        const float nivel = medir_nivel(q).rms_dbfs;
        const bool falando = voz.processar(q, nivel);
        analisador.processar(q, v);
        const auto ouvido = r.processar(mfcc.extrair(analisador.potencia()), falando);
        if constexpr (std::is_invocable_v<decltype(quadro), decltype(ouvido), float>) quadro(ouvido, nivel);
        else quadro(ouvido);
    }
    return true;
}

// Lê "arquivo.wav<TAB>primeiro quadro<TAB>quadros", repetido, e recorta as amostras.
inline bool ler_amostras(std::istream& campos, Reconhecedor& r, std::size_t lado, std::vector<Amostra>& saida) {
    std::string arquivo, de, quantos;
    while (std::getline(campos, arquivo, '\t') && std::getline(campos, de, '\t') && std::getline(campos, quantos, '\t')) {
        const std::size_t inicio = std::stoul(de);
        const std::size_t fim = inicio + std::stoul(quantos);
        Amostra a;
        std::size_t t = 0;
        const auto guardar = [&](const std::optional<FonemaOuvido>&) {
            if (!r.pontuou()) return;
            // Com a margem de contexto em cada ponta.
            if (t + lado >= inicio && t < fim + lado) a.insert(a.end(), r.mfcc_central().begin(), r.mfcc_central().end());
            ++t;
        };
        if (!passar(arquivo, r, guardar)) return false;
        saida.push_back(std::move(a));
    }
    return true;
}

} // namespace vozcore
