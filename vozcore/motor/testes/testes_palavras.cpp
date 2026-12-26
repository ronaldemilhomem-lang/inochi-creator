// As "vozes" daqui são sorteadas a partir do próprio modelo: conferem o
// encadeamento da busca, não a precisão. Essa é medida em validacao/.
#include "conferir.hpp"
#include "gravacao.hpp"
#include "motor.hpp"

#include <algorithm>
#include <random>

namespace {

using namespace vozcore;

// Quadros projetados que o modelo reconhece como a pronúncia dada.
std::vector<float> falar(const ModeloFonetico& m, const std::string& pronuncia, unsigned semente) {
    std::mt19937 sorteio(semente);
    std::normal_distribution<float> d(0, 0.5F);
    std::vector<float> x;
    for (const auto& posicao : fonemas_da_palavra(pronuncia))
        for (const auto f : posicao.front())
            for (std::size_t q = 0; q < 9; ++q) {
                const std::size_t k = (3U * f + q / 3) * m.misturas;
                for (std::size_t i = 0; i < m.dimensao; ++i)
                    x.push_back(m.media[k * m.dimensao + i] + d(sorteio) / std::sqrt(m.precisao[k * m.dimensao + i]));
            }
    return x;
}

// `pausa`: quadros entre as palavras. `eco`: quantos deles, no começo, o laço ainda ouve como fala.
// `queda`: quanto o som baixa nas pausas, em dB.
std::vector<PalavraOuvida> ouvir(Vocabulario& v, const ModeloFonetico& m, const std::vector<std::string>& frase, std::size_t pausa = 20, std::size_t eco = 0, float queda = 0) {
    std::vector<float> x;
    std::vector<float> niveis;
    std::vector<std::size_t> fins;
    const auto silencio = [&](std::size_t quadros) {
        niveis.insert(niveis.end(), quadros, -20 - queda);
        for (std::size_t q = 0; q < quadros; ++q)
            x.insert(x.end(), m.media.begin() + static_cast<std::ptrdiff_t>(m.misturas * m.dimensao),
                     m.media.begin() + static_cast<std::ptrdiff_t>((m.misturas + 1) * m.dimensao));
    };
    silencio(20);
    unsigned semente = 1;
    for (const auto& p : frase) {
        const auto y = falar(m, p, semente++);
        x.insert(x.end(), y.begin(), y.end());
        niveis.insert(niveis.end(), y.size() / m.dimensao, -20.0F);
        fins.push_back(x.size() / m.dimensao);
        silencio(pausa);
    }
    silencio(20);
    std::vector<PalavraOuvida> saida;
    std::vector<float> logs(m.estados);
    for (std::size_t i = 0; i < x.size(); i += m.dimensao) {
        const auto q = std::span<const float>(x).subspan(i, m.dimensao);
        m.pontuar(q, logs);
        const auto melhor = std::max_element(logs.begin(), logs.end());
        // O laço de verdade ainda paga trocas de estado e a sequência de fonemas,
        // perto de 1 por quadro.
        const auto t = i / m.dimensao;
        const bool ecoando = std::any_of(fins.begin(), fins.end(), [&](std::size_t f) { return t >= f && t < f + eco; });
        if (const auto p = v.processar(logs, *melhor - 1, melhor - logs.begin() < 3 && !ecoando, q, niveis[std::min(t + m.lado, niveis.size() - 1)])) saida.push_back(*p);
    }
    return saida;
}

void acha_so_o_que_foi_cadastrado() {
    const auto m = ModeloFonetico::carregar(MODELO);
    CONFERIR(m != nullptr);
    if (!m) return;
    Vocabulario v(m);
    CONFERIR(v.cadastrar(1, "começar") && v.cadastrar(2, "parar, para") && v.cadastrar(3, "gato") && v.cadastrar(4, "gatu"));
    CONFERIR(v.cadastrar(5, "lá"));
    CONFERIR(!v.cadastrar(6, "123") && !v.cadastrar(7, ""));
    CONFERIR(!v.cadastrar(8, "casa", {Amostra(5, 0.0F)}));

    auto o = ouvir(v, *m, {"começar", "janela", "gato"});
    CONFERIR(o.size() == 2);
    if (o.size() == 2) {
        CONFERIR(o[0].id == 1 && o[1].id == 3);
        CONFERIR(o[0].inicio >= 17 && o[0].inicio <= 23);
        CONFERIR(o[1].segunda == 4); // soa igual, então disputou o mesmo trecho
    }
    v.reiniciar();
    o = ouvir(v, *m, {"lá"});
    CONFERIR(o.size() == 1 && o[0].id == 5);
    v.reiniciar();
    o = ouvir(v, *m, {"lá"}, 20, 8); // o eco depois da palavra não desfaz a pausa
    CONFERIR(o.size() == 1 && o[0].id == 5 && o[0].isolada);

    // O laço não volta ao silêncio a tempo: vale a queda do som, se ela for de uma pausa de verdade.
    CONFERIR(ouvir(v, *m, {"lá"}, 30, 30).empty());
    CONFERIR(ouvir(v, *m, {"lá"}, 30, 30, 12).empty());
    o = ouvir(v, *m, {"lá"}, 30, 30, 35);
    CONFERIR(o.size() == 1 && o[0].id == 5 && o[0].isolada);
    v.reiniciar();
    CONFERIR(ouvir(v, *m, {"lá", "salada"}, 7).empty()); // pausa curta, no meio da frase
    v.reiniciar();
    v.remover(3);
    v.remover(4);
    CONFERIR(ouvir(v, *m, {"salada"}).empty()); // "la" no meio de outra palavra não conta
}

void dtw_aceita_ritmos_diferentes() {
    std::vector<float> a;
    std::vector<float> lento;
    std::vector<float> outra;
    for (int i = 0; i < 20; ++i) {
        a.push_back(static_cast<float>(i));
        lento.insert(lento.end(), i % 2 == 0 ? 2U : 1U, static_cast<float>(i));
        outra.push_back(static_cast<float>(20 - i));
    }
    CONFERIR(distancia_dtw(a, a, 1) == 0 && distancia_dtw(a, lento, 1) == 0);
    CONFERIR(distancia_dtw(a, outra, 1) > 2);
    CONFERIR(std::isinf(distancia_dtw(a, std::span(a).first(8), 1)));
}

void adaptar_aproxima_o_modelo_dos_exemplos() {
    const auto m = ModeloFonetico::carregar(MODELO);
    if (!m) return;
    // Sem exemplos úteis, nada muda.
    const auto igual = m->adaptar({});
    double maior = 0;
    for (std::size_t i = 0; i < m->media.size(); ++i) maior = std::max<double>(maior, std::abs(m->media[i] - igual->media[i]));
    CONFERIR(maior < 1e-3);
    Amostra a(40 * n_mfcc, 0.5F);
    const std::vector<Exemplo> e(5, {"a", a});
    const auto novo = m->adaptar(e);
    const auto x = m->preparar(a);
    std::vector<float> antes(m->estados);
    std::vector<float> depois(m->estados);
    m->pontuar(std::span(x).first(m->dimensao), antes);
    novo->pontuar(std::span(x).first(m->dimensao), depois);
    CONFERIR(depois[4] > antes[4]);
}

void gravacoes_ruins_sao_recusadas() {
    const auto m = ModeloFonetico::carregar(MODELO);
    if (!m) return;
    std::mt19937 sorteio(9);
    std::normal_distribution<float> d(0, 1);
    // Um som parecido com voz: harmônicos de 140 Hz.
    const auto gravar = [&](double segundos, float altura, float ruido, double antes = 0.4) {
        std::vector<float> x(static_cast<std::size_t>((antes + segundos + 0.4) * 16000));
        const auto i0 = static_cast<std::size_t>(antes * 16000);
        const auto i1 = i0 + static_cast<std::size_t>(segundos * 16000);
        for (std::size_t i = 0; i < x.size(); ++i) {
            double v = 0;
            if (i >= i0 && i < i1)
                for (int h = 1; h < 20; ++h) v += std::sin(2 * std::numbers::pi * 140 * h * static_cast<double>(i) / 16000) / h;
            x[i] = std::clamp(altura * static_cast<float>(v) + ruido * d(sorteio), -1.0F, 1.0F);
        }
        return x;
    };
    Amostra a;
    const auto avaliar = [&](const std::vector<float>& x, bool curta) { return avaliar_gravacao(m, x, curta, {}, 0, a); };
    auto q = avaliar(gravar(0.5, 0.1F, 0.0005F), false);
    CONFERIR(q.problemas == 0 && q.duracao_ms >= 470 && q.duracao_ms <= 560 && q.acima_do_ruido_db > 30);
    CONFERIR(a.size() == (q.duracao_ms / 10 + 2 * m->lado) * n_mfcc);
    CONFERIR((avaliar(gravar(0.5, 0.0F, 0.0005F), false).problemas & VZ_GRAVACAO_SEM_VOZ) != 0 && a.empty());
    CONFERIR((avaliar(gravar(0.5, 2.0F, 0.0005F), false).problemas & VZ_GRAVACAO_SATURADA) != 0 && a.empty());
    // Um clique do mouse antes da palavra encosta no máximo, mas a palavra está boa.
    auto com_clique = gravar(0.5, 0.1F, 0.0005F);
    std::fill_n(com_clique.begin() + 1600, 3, 1.0F);
    q = avaliar(com_clique, false);
    CONFERIR(q.problemas == 0 && q.inicio_ms >= 370 && !a.empty());
    CONFERIR((avaliar(gravar(0.12, 0.1F, 0.0005F), false).problemas & VZ_GRAVACAO_CURTA) != 0);
    CONFERIR((avaliar(gravar(4, 0.1F, 0.0005F), false).problemas & VZ_GRAVACAO_LONGA) != 0);
    CONFERIR((avaliar(gravar(0.5, 0.1F, 0.0005F, 0.0), false).problemas & VZ_GRAVACAO_CORTADA) != 0);
    q = avaliar(gravar(0.5, 0.1F, 0.04F), false);
    CONFERIR(q.problemas != 0 && a.empty());
}

} // namespace

void testes_palavras() {
    acha_so_o_que_foi_cadastrado();
    dtw_aceita_ritmos_diferentes();
    adaptar_aproxima_o_modelo_dos_exemplos();
    gravacoes_ruins_sao_recusadas();
}
