#include "gravacao.hpp"

#include "analise.hpp"
#include "mfcc.hpp"
#include "nivel.hpp"
#include "tratamento.hpp"
#include "voz.hpp"

#include <algorithm>
#include <cmath>

namespace vozcore {
namespace {

// Som cortado deixa vários valores seguidos iguais no topo, mesmo que o ganho
// tenha mudado a altura do topo depois.
bool saturada(std::span<const float> x) {
    float pico = 0;
    for (const float v : x) pico = std::max(pico, std::abs(v));
    if (pico >= 0.9999F) return true;
    if (pico < 0.05F) return false;
    int seguidos = 0;
    int topos = 0;
    float anterior = 0;
    for (const float v : x) {
        seguidos = std::abs(v) > 0.999F * pico && v * anterior > 0 ? seguidos + 1 : 0;
        if (seguidos == 3) ++topos; // quatro amostras coladas no topo
        anterior = v;
    }
    return topos >= 3;
}

float percentil(std::vector<float> v, double p) {
    const auto k = v.begin() + static_cast<std::ptrdiff_t>(p * static_cast<double>(v.size() - 1));
    std::nth_element(v.begin(), k, v.end());
    return *k;
}

} // namespace

vz_qualidade avaliar_gravacao(std::shared_ptr<const ModeloFonetico> modelo, std::span<const float> audio, bool curta,
                              const std::vector<float>& media, std::uint32_t vistos, Amostra& amostra) {
    amostra.clear();
    vz_qualidade q{};
    q.voz_dbfs = piso_dbfs;

    FiltroDeGraves graves;
    DetectorDeVoz voz;
    Analisador analisador;
    Reconhecedor r(modelo);
    if (!media.empty()) r.usar_media(media, vistos);
    const ExtratorMfcc mfcc;
    std::vector<Mfcc> quadros;
    std::vector<float> niveis;
    std::vector<bool> falas;
    const auto passar = [&](std::span<const float> x) {
        Quadro b{};
        std::copy(x.begin(), x.end(), b.begin());
        graves.processar(b);
        const float rms = medir_nivel(b).rms_dbfs;
        const bool fala = voz.processar(b, rms);
        vz_quadro ignorado{};
        analisador.processar(b, ignorado);
        r.processar(mfcc.extrair(analisador.potencia()), fala);
        if (r.pontuou()) quadros.push_back(r.mfcc_central());
        niveis.push_back(rms);
        falas.push_back(fala);
    };
    // A gravação passa antes só pelo detector, para ele já conhecer o fundo: sem
    // isso, uma voz que começa no primeiro quadro seria tomada por ruído.
    for (std::size_t i = 0; i + amostras_por_quadro <= audio.size(); i += amostras_por_quadro) {
        Quadro b{};
        std::copy_n(audio.begin() + static_cast<std::ptrdiff_t>(i), amostras_por_quadro, b.begin());
        graves.processar(b);
        voz.processar(b, medir_nivel(b).rms_dbfs);
    }
    graves = {};
    for (std::size_t i = 0; i + amostras_por_quadro <= audio.size(); i += amostras_por_quadro)
        passar(audio.subspan(i, amostras_por_quadro));
    const std::size_t total = niveis.size();
    for (std::size_t i = 0; i < modelo->lado; ++i) passar({}); // completa o contexto do fim
    niveis.resize(total);
    falas.resize(total);

    // O trecho é o que cerca o quadro de voz mais alto. Um estalo longe dele fica de fora.
    std::size_t inicio = total;
    for (std::size_t t = 0; t < total; ++t)
        if (falas[t] && (inicio == total || niveis[t] > niveis[inicio])) inicio = t;
    if (inicio == total) {
        q.problemas |= VZ_GRAVACAO_SEM_VOZ;
        return q;
    }
    constexpr std::size_t pausa = 15; // quadros sem voz que ainda são da mesma palavra
    std::size_t fim = inicio + 1;
    for (std::size_t t = fim; t < total && t < fim + pausa; ++t)
        if (falas[t]) fim = t + 1;
    for (std::size_t t = inicio; t > 0 && t + pausa > inicio; --t)
        if (falas[t - 1]) inicio = t - 1;
    std::vector<float> com;
    std::vector<float> sem;
    for (std::size_t t = 0; t < total; ++t) (t >= inicio && t < fim ? com : sem).push_back(niveis[t]);
    q.voz_dbfs = percentil(com, 0.8);
    // O detector demora 30 ms para abrir e 80 ms para fechar; aqui o trecho é
    // ajustado pelo nível, até perto do fundo.
    const float fundo = sem.empty() ? q.voz_dbfs : percentil(sem, 0.5);
    while (inicio > 0 && niveis[inicio - 1] > std::max(q.voz_dbfs - 20, fundo + 6)) --inicio;
    while (fim > inicio + 1 && niveis[fim - 1] < std::max(q.voz_dbfs - 25, fundo + 3)) --fim;
    q.acima_do_ruido_db = q.voz_dbfs - fundo;
    q.inicio_ms = static_cast<std::uint32_t>(inicio * 10);
    q.duracao_ms = static_cast<std::uint32_t>((fim - inicio) * 10);
    // Só o som da palavra conta: o clique do mouse ou um estalo antes dela não estraga a gravação.
    if (saturada(audio.subspan(inicio * amostras_por_quadro, (fim - inicio) * amostras_por_quadro))) q.problemas |= VZ_GRAVACAO_SATURADA;

    if (inicio < 5 || fim + 5 > total) q.problemas |= VZ_GRAVACAO_CORTADA;
    if (!sem.empty() && q.acima_do_ruido_db < 15) q.problemas |= VZ_GRAVACAO_COM_RUIDO;
    if (q.duracao_ms < (curta ? 80U : 200U)) q.problemas |= VZ_GRAVACAO_CURTA;
    if (q.duracao_ms > (curta ? 1500U : 3000U)) q.problemas |= VZ_GRAVACAO_LONGA;
    if (q.problemas != 0) return q;

    const std::size_t lado = modelo->lado;
    for (std::size_t t = inicio; t < fim + 2 * lado; ++t) {
        const auto i = std::clamp<std::ptrdiff_t>(static_cast<std::ptrdiff_t>(t) - static_cast<std::ptrdiff_t>(lado), 0,
                                                  static_cast<std::ptrdiff_t>(quadros.size()) - 1);
        const auto& m = quadros[static_cast<std::size_t>(i)];
        amostra.insert(amostra.end(), m.begin(), m.end());
    }
    return q;
}

} // namespace vozcore
