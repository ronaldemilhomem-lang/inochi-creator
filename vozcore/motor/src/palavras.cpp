#include "palavras.hpp"

#include "lote.hpp"

#include <algorithm>
#include <cmath>
#include <limits>

namespace vozcore {
namespace {
constexpr float nada = -std::numeric_limits<float>::infinity();

float confianca(const std::array<float, 8>& w, const PalavraOuvida& o, bool com_amostra) {
    float nota = w[0] + w[1] * o.folga + w[2] * o.media + w[3] * o.pior + w[4] * o.fonemas +
                 w[5] * std::log(static_cast<float>(o.duracao));
    if (com_amostra) nota += w[6] + w[7] * o.dtw; // a voz da pessoa diz mais que o modelo geral
    return 1 / (1 + std::exp(-nota));
}
}

float distancia_dtw(std::span<const float> a, std::span<const float> b, std::size_t dimensao) {
    const std::size_t n = a.size() / dimensao;
    const std::size_t m = b.size() / dimensao;
    constexpr float infinito = std::numeric_limits<float>::infinity();
    if (n == 0 || m == 0 || n > 2 * m || m > 2 * n) return infinito;
    // Passo simétrico: a diagonal conta duas vezes, e a soma dos pesos é n + m.
    std::vector<float> antes(m + 1, infinito);
    std::vector<float> agora(m + 1, infinito);
    antes[0] = 0;
    for (std::size_t i = 1; i <= n; ++i) {
        agora[0] = infinito;
        const float* x = a.data() + (i - 1) * dimensao;
        for (std::size_t j = 1; j <= m; ++j) {
            const float* y = b.data() + (j - 1) * dimensao;
            const float d = std::sqrt(distancia2(x, y, dimensao) / static_cast<float>(dimensao));
            agora[j] = std::min({antes[j - 1] + 2 * d, antes[j] + d, agora[j - 1] + d});
        }
        std::swap(antes, agora);
    }
    return antes[m] / static_cast<float>(n + m);
}

NotaDosSons notar_sons(const Rede& rede, std::span<const std::uint16_t> caminho, std::span<const float> logs, std::size_t estados) {
    NotaDosSons saida;
    float total = 0;
    float soma = 0;
    int quadros = 0;
    int sons = 0;
    for (std::size_t t = caminho.size(); t-- > 0;) {
        const float* l = logs.data() + t * estados;
        const auto s = caminho[t];
        // Chance do fonema esperado neste quadro, contra todos os outros. O piso
        // impede que um único quadro estranho decida tudo.
        const float maior = *std::max_element(l, l + estados);
        float todos = 0;
        float este = 0;
        const std::size_t f = rede.estado[s] / 3U;
        for (std::size_t e = 0; e < estados; ++e) {
            const float v = l[e] > maior - 20 ? std::exp(l[e] - maior) : 0.0F;
            todos += v;
            if (e / 3 == f) este += v;
        }
        soma += std::max(-8.0F, std::log(este / todos + 1e-9F));
        ++quadros;
        if (rede.estado[s] % 3 == 0 && (t == 0 || caminho[t - 1] != s)) { // começo de um fonema
            const float nota = soma / static_cast<float>(quadros);
            total += nota;
            saida.pior = std::min(saida.pior, nota);
            ++sons;
            soma = 0;
            quadros = 0;
        }
    }
    saida.fonemas = static_cast<float>(sons);
    saida.media = total / saida.fonemas;
    return saida;
}

std::optional<NotaDosSons> conferir_amostra(const ModeloFonetico& modelo, const std::string& pronuncia, const Amostra& amostra) {
    const auto x = modelo.preparar(amostra);
    const std::size_t D = modelo.dimensao;
    const std::size_t E = modelo.estados;
    const std::size_t T = x.size() / D;
    std::vector<float> logs(T * E);
    for (std::size_t t = 0; t < T; ++t)
        modelo.pontuar(std::span(x).subspan(t * D, D), std::span(logs).subspan(t * E, E));
    const auto rede = Rede::criar(pronuncia);
    const auto caminho = alinhar(rede, logs, E);
    if (caminho.empty()) return std::nullopt;
    return notar_sons(rede, caminho, logs, E);
}

Vocabulario::Vocabulario(std::shared_ptr<const ModeloFonetico> modelo)
    : modelo_(std::move(modelo)), logs_(historico * modelo_->estados), x_(historico * modelo_->dimensao) {}

bool Vocabulario::cadastrar(std::uint32_t id, const std::string& pronuncia, const std::vector<Amostra>& amostras) {
    Palavra p;
    p.id = id;
    p.rede = Rede::criar(pronuncia);
    if (p.rede.estado.empty() || p.rede.estado.size() > 2000) return false;
    for (const auto& a : amostras) {
        p.amostras.push_back(modelo_->preparar(a));
        if (p.amostras.back().empty()) return false;
    }
    p.nota.assign(p.rede.estado.size(), nada);
    p.nova = p.nota;
    p.inicio.assign(p.rede.estado.size(), 0);
    p.novo_inicio = p.inicio;
    remover(id);
    palavras_.push_back(std::move(p));
    return true;
}

void Vocabulario::remover(std::uint32_t id) {
    std::erase_if(palavras_, [id](const Palavra& p) { return p.id == id; });
}

void Vocabulario::reiniciar() noexcept {
    for (auto& p : palavras_) std::fill(p.nota.begin(), p.nota.end(), nada);
    candidatas_.clear();
    tempo_ = 0;
}

std::optional<PalavraOuvida> Vocabulario::processar(std::span<const float> logs, float ganho, bool silencio,
                                                    std::span<const float> x) {
    const auto t = tempo_++;
    std::copy(logs.begin(), logs.end(), logs_.begin() + static_cast<std::ptrdiff_t>((t % historico) * logs.size()));
    std::copy(x.begin(), x.end(), x_.begin() + static_cast<std::ptrdiff_t>((t % historico) * x.size()));
    silencio_[t % historico] = silencio;

    for (auto& p : palavras_) {
        for (std::size_t s = 0; s < p.rede.estado.size(); ++s) {
            const auto e = p.rede.estado[s];
            float melhor = p.nota[s] + modelo_->fica[e];
            auto inicio = p.inicio[s];
            for (const auto a : p.rede.antes[s]) {
                // O laço de fonemas vale 0 em todo quadro; a palavra parte dele.
                const float v = a == Rede::entrada ? 0.0F : p.nota[a] + modelo_->sai[p.rede.estado[a]];
                if (v > melhor) {
                    melhor = v;
                    inicio = a == Rede::entrada ? t : p.inicio[a];
                }
            }
            p.nova[s] = melhor + logs[e] - ganho;
            p.novo_inicio[s] = inicio;
        }
        std::swap(p.nota, p.nova);
        std::swap(p.inicio, p.novo_inicio);

        for (const auto s : p.rede.saidas) {
            const auto duracao = t + 1 - p.inicio[s];
            if (!(p.nota[s] > nada) || duracao < 6 || duracao > historico - 64) continue;
            // Com amostras há uma segunda prova, então a primeira peneira é mais larga.
            const float folga = p.amostras.empty() ? folga_minima : 2 * folga_minima;
            if (p.nota[s] / static_cast<float>(duracao) < folga) continue;
            PalavraOuvida o;
            o.id = p.id;
            o.inicio = p.inicio[s];
            o.duracao = static_cast<std::uint32_t>(duracao);
            o.folga = p.nota[s];
            medir(p, o);
            disputar(o);
        }
    }
    const auto pronta = std::find_if(candidatas_.begin(), candidatas_.end(), [&](const PalavraOuvida& c) {
        return t + 1 >= c.inicio + c.duracao + espera;
    });
    if (pronta == candidatas_.end()) return std::nullopt;
    auto o = *pronta;
    candidatas_.erase(pronta);
    if (!aceitar(o)) return std::nullopt;
    return o;
}

// Trechos sobrepostos disputam entre si; fica o de maior confiança.
void Vocabulario::disputar(const PalavraOuvida& nova) {
    auto o = nova;
    for (auto c = candidatas_.begin(); c != candidatas_.end();) {
        if (o.inicio >= c->inicio + c->duracao || c->inicio >= o.inicio + o.duracao) {
            ++c;
            continue;
        }
        if (o.confianca <= c->confianca) {
            if (o.id != c->id && c->segunda == 0) c->segunda = o.id;
            return;
        }
        o.segunda = o.id != c->id ? c->id : c->segunda;
        c = candidatas_.erase(c);
    }
    candidatas_.push_back(o);
}

// Uma palavra dita sozinha engana menos que um trecho parecido no meio da fala, e
// por isso tem calibração própria. Sílabas e palavras muito curtas aparecem por acaso dentro de outras. Elas só
// valem quando ditas sozinhas, entre dois silêncios.
bool Vocabulario::aceitar(PalavraOuvida& o) const noexcept {
    const auto p = std::find_if(palavras_.begin(), palavras_.end(), [&](const Palavra& q) { return q.id == o.id; });
    if (p == palavras_.end()) return false;
    const auto conta = [&](std::uint64_t de, std::uint64_t ate) {
        int n = 0;
        for (auto i = de; i < ate; ++i) n += silencio_[i % historico] ? 1 : 0;
        return n;
    };
    const auto fim = o.inicio + o.duracao;
    o.isolada = (o.inicio < 8 || conta(o.inicio - 8, o.inicio) >= 4) && conta(fim, fim + 12) >= 6;
    if (o.isolada) o.confianca = confianca(modelo_->isolada, o, !p->amostras.empty());
    return o.isolada || p->rede.minimo_de_fonemas >= 4;
}

void Vocabulario::medir(const Palavra& p, PalavraOuvida& o) const {
    // Realinha só este trecho, para achar a nota de cada fonema.
    const std::size_t T = o.duracao;
    const std::size_t E = modelo_->estados;
    std::vector<float> trecho(T * E);
    for (std::size_t t = 0; t < T; ++t)
        std::copy_n(logs_.begin() + static_cast<std::ptrdiff_t>(((o.inicio + t) % historico) * E), E,
                    trecho.begin() + static_cast<std::ptrdiff_t>(t * E));
    const auto caminho = alinhar(p.rede, trecho, E);
    if (caminho.empty()) return;
    const auto nota = notar_sons(p.rede, caminho, trecho, E);
    o.media = nota.media;
    o.pior = nota.pior;
    o.fonemas = nota.fonemas;
    if (!p.amostras.empty()) {
        const std::size_t D = modelo_->dimensao;
        trecho.resize(T * D);
        for (std::size_t t = 0; t < T; ++t)
            std::copy_n(x_.begin() + static_cast<std::ptrdiff_t>(((o.inicio + t) % historico) * D), D,
                        trecho.begin() + static_cast<std::ptrdiff_t>(t * D));
        o.dtw = 3;
        for (const auto& a : p.amostras) o.dtw = std::min(o.dtw, distancia_dtw(trecho, a, D));
    }
    o.confianca = confianca(modelo_->palavra, o, !p.amostras.empty());
}

} // namespace vozcore
