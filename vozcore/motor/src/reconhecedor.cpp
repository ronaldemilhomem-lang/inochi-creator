#include "reconhecedor.hpp"

#include "lote.hpp"

#include <algorithm>
#include <cmath>
#include <cstring>
#include <filesystem>
#include <fstream>
#include <limits>

namespace vozcore {

std::shared_ptr<const ModeloFonetico> ModeloFonetico::carregar(const std::string& caminho) {
    // O caminho vem em UTF-8; no Windows, um ifstream comum o leria errado.
    std::ifstream f(std::filesystem::path(std::u8string(caminho.begin(), caminho.end())), std::ios::binary);
    char marca[4]{};
    std::uint32_t cab[5]{};
    if (!f.read(marca, 4) || std::memcmp(marca, "VZF1", 4) != 0 || !f.read(reinterpret_cast<char*>(cab), sizeof(cab)))
        return nullptr;
    const auto [n, m, d, lado, mf] = cab;
    if (n != fonemas.size() || m == 0 || m > 64 || d == 0 || d > 200 || lado > 8 || mf != n_mfcc) return nullptr;
    auto modelo = std::make_shared<ModeloFonetico>();
    modelo->estados = 3 * n;
    modelo->misturas = m;
    modelo->dimensao = d;
    modelo->lado = lado;
    const auto ler = [&f](std::vector<float>& v, std::size_t quantos) {
        v.resize(quantos);
        f.read(reinterpret_cast<char*>(v.data()), static_cast<std::streamsize>(quantos * sizeof(float)));
        return f && std::all_of(v.begin(), v.end(), [](float x) { return std::isfinite(x); });
    };
    const std::size_t e = modelo->estados;
    const std::size_t emenda = (2 * lado + 1) * n_mfcc;
    std::vector<float> peso;
    std::vector<float> calibracao;
    if (!ler(modelo->media_inicial, n_mfcc) || !ler(modelo->projecao, d * emenda) || !ler(modelo->desvio, d) ||
        !ler(modelo->transicao, n * n) || !ler(modelo->fica, e) || !ler(peso, e * m) || !ler(modelo->media, e * m * d) ||
        !ler(modelo->precisao, e * m * d) || !ler(calibracao, 18) || f.peek() != std::ifstream::traits_type::eof())
        return nullptr;
    // Deixa pronta a parte da conta que não depende do som.
    modelo->constante.resize(e * m);
    for (std::size_t k = 0; k < e * m; ++k) {
        double soma = peso[k];
        for (std::size_t i = 0; i < d; ++i) {
            const double p = modelo->precisao[k * d + i];
            if (p <= 0) return nullptr;
            soma += 0.5 * std::log(p / 6.283185307179586);
        }
        modelo->constante[k] = static_cast<float>(soma);
    }
    modelo->sai.resize(e);
    for (std::size_t i = 0; i < e; ++i) {
        const float p = modelo->fica[i];
        if (!(p > 0 && p < 1)) return nullptr;
        modelo->sai[i] = std::log(1 - p);
        modelo->fica[i] = std::log(p);
    }
    modelo->escala = calibracao[0];
    modelo->base = calibracao[1];
    std::copy_n(calibracao.begin() + 2, 8, modelo->palavra.begin());
    std::copy_n(calibracao.begin() + 10, 8, modelo->isolada.begin());
    return modelo;
}

Rede Rede::criar(const std::string& pronuncia) {
    Rede r;
    r.minimo_de_fonemas = std::numeric_limits<std::uint32_t>::max();
    if (pronuncia.size() > 1000) return r; // os estados são contados em 16 bits
    const auto fonema = [&r](std::uint8_t f, const std::vector<std::uint16_t>& entradas) {
        for (std::uint8_t k = 0; k < 3; ++k) {
            const auto i = static_cast<std::uint16_t>(r.estado.size());
            r.estado.push_back(static_cast<std::uint8_t>(3 * f + k));
            r.antes.push_back(k == 0 ? entradas : std::vector<std::uint16_t>{static_cast<std::uint16_t>(i - 1)});
        }
        return static_cast<std::uint16_t>(r.estado.size() - 1);
    };
    for (std::size_t de = 0; de <= pronuncia.size();) {
        const auto ate = std::min(pronuncia.find(',', de), pronuncia.size());
        std::vector<Posicao> posicoes;
        // Uma entrada pode ter mais de uma palavra: "bom dia".
        for (std::size_t i = de; i < ate;) {
            const auto fim = std::min(pronuncia.find(' ', i), ate);
            const auto parte = std::string_view(pronuncia).substr(i, fim - i);
            i = fim + 1;
            if (parte.size() > 2 && parte.front() == '/' && parte.back() == '/') {
                const auto simbolo = parte.substr(1, parte.size() - 2);
                for (std::uint8_t f = 1; f < fonemas.size(); ++f)
                    if (simbolo == fonemas[f].simbolo) posicoes.push_back({{f}});
                continue;
            }
            for (auto& q : fonemas_da_palavra(parte)) posicoes.push_back(std::move(q));
        }
        de = ate + 1;
        if (posicoes.empty() || r.estado.size() > 2000) continue;
        std::vector<std::uint16_t> saidas{entrada};
        std::uint32_t minimo = 0;
        for (const auto& posicao : posicoes) {
            std::vector<std::uint16_t> novas;
            std::size_t menor = 99;
            for (const auto& forma : posicao) {
                auto e = saidas;
                for (const auto f : forma) e = {fonema(f, e)};
                novas.insert(novas.end(), e.begin(), e.end());
                menor = std::min(menor, forma.size());
            }
            minimo += static_cast<std::uint32_t>(menor);
            std::sort(novas.begin(), novas.end());
            novas.erase(std::unique(novas.begin(), novas.end()), novas.end());
            saidas = std::move(novas);
        }
        for (const auto s : saidas)
            if (s != entrada) r.saidas.push_back(s);
        r.minimo_de_fonemas = std::min(r.minimo_de_fonemas, minimo);
    }
    if (r.saidas.empty()) r.estado.clear();
    return r;
}

std::vector<std::uint16_t> alinhar(const Rede& rede, std::span<const float> logs, std::size_t estados) {
    constexpr float nada = -std::numeric_limits<float>::infinity();
    const std::size_t S = rede.estado.size();
    const std::size_t T = logs.size() / estados;
    if (S == 0 || T == 0) return {};
    std::vector<float> d(S, nada);
    std::vector<float> n(S);
    std::vector<std::uint16_t> volta(S * T);
    for (std::size_t t = 0; t < T; ++t) {
        const float* l = logs.data() + t * estados;
        for (std::size_t s = 0; s < S; ++s) {
            float melhor = d[s];
            auto de = static_cast<std::uint16_t>(s);
            for (const auto a : rede.antes[s]) {
                const float v = a == Rede::entrada ? (t == 0 ? 0.0F : nada) : d[a];
                if (v > melhor) {
                    melhor = v;
                    de = a;
                }
            }
            n[s] = melhor + l[rede.estado[s]];
            volta[t * S + s] = de;
        }
        std::swap(d, n);
    }
    auto s = *std::max_element(rede.saidas.begin(), rede.saidas.end(), [&](auto a, auto b) { return d[a] < d[b]; });
    if (!(d[s] > nada)) return {};
    std::vector<std::uint16_t> caminho(T);
    for (std::size_t t = T; t-- > 0;) {
        caminho[t] = s;
        s = volta[t * S + s];
    }
    return caminho;
}

std::vector<float> ModeloFonetico::preparar(const Amostra& amostra) const {
    const std::size_t T = amostra.size() / n_mfcc;
    if (amostra.size() % n_mfcc != 0 || T <= 2 * lado) return {};
    if (!std::all_of(amostra.begin(), amostra.end(), [](float v) { return std::abs(v) < 1e4F; })) return {}; // MFCC de verdade ficam bem abaixo
    std::vector<float> x((T - 2 * lado) * dimensao);
    for (std::size_t t = 0; t < T - 2 * lado; ++t)
        projetar(std::span(amostra).subspan(t * n_mfcc, (2 * lado + 1) * n_mfcc), std::span(x).subspan(t * dimensao, dimensao));
    return x;
}

namespace {

// MLLR: uma única transformação linear leva todas as médias na direção da voz da
// pessoa, inclusive as de sons que ela não gravou. A regularização puxa a
// transformação para "não mudar nada" quando há poucos exemplos.
void girar_medias(ModeloFonetico& m, const std::vector<double>& n, const std::vector<double>& soma) {
    const std::size_t D = m.dimensao;
    const std::size_t L = D + 1; // médias e um deslocamento
    constexpr double lambda = 1000;
    std::vector<double> linhas(D * L);
    std::vector<double> G(L * L);
    std::vector<double> z(L);
    std::vector<double> xi(L, 1.0);
    for (std::size_t i = 0; i < D; ++i) {
        std::fill(G.begin(), G.end(), 0.0);
        std::fill(z.begin(), z.end(), 0.0);
        for (std::size_t k = 0; k < n.size(); ++k) {
            if (n[k] < 1e-3) continue;
            for (std::size_t j = 0; j < D; ++j) xi[j] = m.media[k * D + j];
            const double p = m.precisao[k * D + i];
            for (std::size_t j = 0; j < L; ++j) {
                z[j] += p * soma[k * D + i] * xi[j];
                for (std::size_t l = 0; l <= j; ++l) G[j * L + l] += p * n[k] * xi[j] * xi[l];
            }
        }
        for (std::size_t j = 0; j < L; ++j) G[j * L + j] += lambda;
        z[i] += lambda;
        // Cholesky: G é simétrica e positiva por causa da regularização.
        for (std::size_t j = 0; j < L; ++j)
            for (std::size_t l = 0; l <= j; ++l) {
                double v = G[j * L + l];
                for (std::size_t q = 0; q < l; ++q) v -= G[j * L + q] * G[l * L + q];
                G[j * L + l] = j == l ? std::sqrt(v) : v / G[l * L + l];
            }
        for (std::size_t j = 0; j < L; ++j) {
            for (std::size_t q = 0; q < j; ++q) z[j] -= G[j * L + q] * z[q];
            z[j] /= G[j * L + j];
        }
        for (std::size_t j = L; j-- > 0;) {
            for (std::size_t q = j + 1; q < L; ++q) z[j] -= G[q * L + j] * z[q];
            z[j] /= G[j * L + j];
        }
        std::copy(z.begin(), z.end(), linhas.begin() + static_cast<std::ptrdiff_t>(i * L));
    }
    const auto antes = m.media;
    for (std::size_t k = 0; k < n.size(); ++k)
        for (std::size_t i = 0; i < D; ++i) {
            double v = linhas[i * L + D];
            for (std::size_t j = 0; j < D; ++j) v += linhas[i * L + j] * antes[k * D + j];
            m.media[k * D + i] = static_cast<float>(v);
        }
}

} // namespace

std::shared_ptr<const ModeloFonetico> ModeloFonetico::adaptar(std::span<const Exemplo> exemplos) const {
    const std::size_t K = estados * misturas;
    std::vector<double> n(K);
    std::vector<double> soma(K * dimensao);
    for (const auto& e : exemplos) {
        const auto x = preparar(e.amostra);
        const std::size_t T = x.size() / dimensao;
        std::vector<float> logs(T * estados);
        for (std::size_t t = 0; t < T; ++t)
            pontuar(std::span(x).subspan(t * dimensao, dimensao), std::span(logs).subspan(t * estados, estados));
        const auto rede = Rede::criar(e.pronuncia);
        const auto caminho = alinhar(rede, logs, estados);
        for (std::size_t t = 0; t < caminho.size(); ++t) {
            const std::size_t estado = rede.estado[caminho[t]];
            const float* v = x.data() + t * dimensao;
            // Divide o quadro entre as gaussianas do estado.
            std::array<float, 64> c{};
            float maior = -std::numeric_limits<float>::infinity();
            for (std::size_t m = 0; m < misturas; ++m) {
                const std::size_t k = estado * misturas + m;
                c[m] = constante[k] - 0.5F * distancia2(v, media.data() + k * dimensao, precisao.data() + k * dimensao, dimensao);
                maior = std::max(maior, c[m]);
            }
            float total = 0;
            for (std::size_t m = 0; m < misturas; ++m) total += c[m] = std::exp(c[m] - maior);
            for (std::size_t m = 0; m < misturas; ++m) {
                const std::size_t k = estado * misturas + m;
                n[k] += c[m] / total;
                for (std::size_t i = 0; i < dimensao; ++i) soma[k * dimensao + i] += static_cast<double>(c[m] / total) * v[i];
            }
        }
    }
    auto novo = std::make_shared<ModeloFonetico>(*this);
    girar_medias(*novo, n, soma);
    // MAP: a média de partida pesa como `tau` quadros; quanto mais exemplos,
    // mais a voz da pessoa manda.
    constexpr double tau = 8;
    for (std::size_t k = 0; k < K; ++k)
        for (std::size_t i = 0; i < dimensao; ++i) {
            auto& u = novo->media[k * dimensao + i];
            u = static_cast<float>((tau * u + soma[k * dimensao + i]) / (tau + n[k]));
        }
    if (!std::all_of(novo->media.begin(), novo->media.end(), [](float v) { return std::isfinite(v); })) return nullptr;
    return novo;
}

void ModeloFonetico::projetar(std::span<const float> emenda, std::span<float> x) const noexcept {
    for (std::size_t i = 0; i < dimensao; ++i)
        x[i] = produto(projecao.data() + i * emenda.size(), emenda.data(), emenda.size()) - desvio[i];
}

void ModeloFonetico::pontuar(std::span<const float> x, std::span<float> logs) const noexcept {
    for (std::size_t e = 0; e < estados; ++e) {
        std::array<float, 64> c;
        float maior = -std::numeric_limits<float>::infinity();
        for (std::size_t m = 0; m < misturas; ++m) {
            const std::size_t k = e * misturas + m;
            c[m] = constante[k] - 0.5F * distancia2(x.data(), media.data() + k * dimensao, precisao.data() + k * dimensao, dimensao);
            maior = std::max(maior, c[m]);
        }
        float total = 0;
        for (std::size_t m = 0; m < misturas; ++m)
            if (c[m] > maior - 12) total += std::exp(c[m] - maior);
        logs[e] = maior + std::log(total);
    }
}

Reconhecedor::Reconhecedor(std::shared_ptr<const ModeloFonetico> modelo)
    : modelo_(std::move(modelo)), contexto_(2 * modelo_->lado + 1), vozes_(contexto_.size()),
      emenda_(contexto_.size() * n_mfcc), x_(modelo_->dimensao), logs_(modelo_->estados), nota_(modelo_->estados),
      nova_(modelo_->estados) {
    for (auto& p : passos_) p.volta.resize(modelo_->estados);
    reiniciar();
}

void Reconhecedor::reiniciar() noexcept {
    media_ = modelo_->media_inicial;
    recebidos_ = tempo_ = 0;
    vistos_ = 0;
    aberto_ = false;
    std::fill(nota_.begin(), nota_.end(), -1e20F);
    nota_[0] = 0; // começa em silêncio
}

std::optional<FonemaOuvido> Reconhecedor::processar(const Mfcc& mfcc, bool voz) noexcept {
    // Média móvel só da voz: tira o "som" do microfone e da sala.
    if (voz) {
        ++vistos_;
        const float peso = 1.0F / static_cast<float>(std::min<std::uint32_t>(vistos_ + 50, 300));
        for (std::size_t i = 0; i < n_mfcc; ++i) media_[i] += (mfcc[i] - media_[i]) * peso;
        vistos_ = std::min<std::uint32_t>(vistos_, 100000);
    }
    Mfcc limpo;
    for (std::size_t i = 0; i < n_mfcc; ++i) limpo[i] = mfcc[i] - media_[i];
    const std::size_t lado = modelo_->lado;
    const std::size_t n = contexto_.size();
    if (recebidos_ == 0) {
        std::fill(contexto_.begin(), contexto_.end(), limpo);
        std::fill(vozes_.begin(), vozes_.end(), voz);
    } else {
        std::rotate(contexto_.begin(), contexto_.begin() + 1, contexto_.end());
        std::rotate(vozes_.begin(), vozes_.begin() + 1, vozes_.end());
        contexto_[n - 1] = limpo;
        vozes_[n - 1] = voz;
    }
    if (++recebidos_ <= lado) return std::nullopt; // ainda falta o contexto da frente
    for (std::size_t q = 0; q < n; ++q)
        std::copy(contexto_[q].begin(), contexto_[q].end(), emenda_.begin() + static_cast<std::ptrdiff_t>(q * n_mfcc));
    modelo_->projetar(emenda_, x_);
    modelo_->pontuar(x_, logs_);

    // Sem atividade vocal, um fonema precisa de provas bem mais fortes.
    if (!vozes_[lado])
        for (std::size_t e = 3; e < logs_.size(); ++e) logs_[e] -= custo_sem_voz;

    constexpr std::size_t N = fonemas.size();
    const auto t = tempo_++;
    auto& passo = passos_[t % historico];
    // Probabilidade de cada fonema só pelo som deste quadro.
    float maior = *std::max_element(logs_.begin(), logs_.end());
    float total = 0;
    for (std::size_t f = 0; f < N; ++f) {
        passo.chance[f] = 0;
        for (std::size_t k = 0; k < 3; ++k) passo.chance[f] += std::exp(std::max(-40.0F, 0.3F * (logs_[3 * f + k] - maior)));
        total += passo.chance[f];
    }
    for (float& c : passo.chance) c /= total;

    // Um passo de Viterbi. Entrar em um fonema custa a sequência e a troca.
    for (std::size_t f = 0; f < N; ++f) {
        std::size_t de = 0;
        float melhor = -std::numeric_limits<float>::infinity();
        for (std::size_t g = 0; g < N; ++g) {
            const float v = nota_[3 * g + 2] + modelo_->sai[3 * g + 2] + peso_da_sequencia * modelo_->transicao[g * N + f];
            if (v > melhor) {
                melhor = v;
                de = 3 * g + 2;
            }
        }
        melhor -= custo_de_troca;
        for (std::size_t k = 0; k < 3; ++k) {
            const std::size_t s = 3 * f + k;
            const float fica = nota_[s] + modelo_->fica[s];
            const float vem = k == 0 ? melhor : nota_[s - 1] + modelo_->sai[s - 1];
            nova_[s] = std::max(fica, vem) + logs_[s];
            passo.volta[s] = static_cast<std::uint8_t>(fica >= vem ? s : k == 0 ? de : s - 1);
        }
    }
    const auto melhor_estado = std::max_element(nova_.begin(), nova_.end());
    maior = ganho_ = *melhor_estado;
    em_silencio_ = melhor_estado - nova_.begin() < 3;
    for (std::size_t s = 0; s < nova_.size(); ++s) nota_[s] = nova_[s] - maior;

    if (t < atraso) return std::nullopt;
    auto s = static_cast<std::size_t>(std::max_element(nota_.begin(), nota_.end()) - nota_.begin());
    for (std::uint64_t i = t; i > t - atraso; --i) s = passos_[i % historico].volta[s];
    return decidir(t - atraso, s);
}

Reconhecedor::Palpite Reconhecedor::palpite(std::size_t espera) const noexcept {
    if (tempo_ <= espera || espera >= historico) return {};
    const std::uint64_t t = tempo_ - 1;
    auto s = static_cast<std::size_t>(std::max_element(nota_.begin(), nota_.end()) - nota_.begin());
    for (std::uint64_t i = t; i > t - espera; --i) s = passos_[i % historico].volta[s];
    const auto f = static_cast<std::uint8_t>(s / 3);
    if (f == 0) return {};
    // A chance no quadro e nos vizinhos, para um quadro ruim não decidir sozinho.
    float soma = 0;
    int n = 0;
    for (std::uint64_t i = t - espera - (t > espera ? 1 : 0); i <= std::min(t, t - espera + 1); ++i, ++n) soma += passos_[i % historico].chance[f];
    return {f, soma / static_cast<float>(n)};
}

std::optional<FonemaOuvido> Reconhecedor::decidir(std::uint64_t t, std::size_t estado) noexcept {
    std::optional<FonemaOuvido> pronto;
    const auto f = static_cast<std::uint8_t>(estado / 3);
    const bool recomecou = estado % 3 == 0 && estado_anterior_ % 3 == 2;
    if (!aberto_ || f != atual_.fonema || (recomecou && f != 0)) {
        pronto = fechar();
        atual_ = {f, t, 0, 0, 0};
        soma_.fill(0);
        aberto_ = true;
    }
    estado_anterior_ = estado;
    ++atual_.duracao;
    const auto& chance = passos_[t % historico].chance;
    for (std::size_t i = 0; i < soma_.size(); ++i) soma_[i] += std::log(chance[i] + 1e-4F);
    return pronto;
}

std::optional<FonemaOuvido> Reconhecedor::fechar() noexcept {
    if (!aberto_) return std::nullopt;
    aberto_ = false;
    auto f = atual_;
    // O quanto o fonema escolhido ganha do segundo colocado, por quadro.
    std::size_t outro = f.fonema == 0 ? 1 : 0;
    for (std::size_t i = 0; i < soma_.size(); ++i)
        if (i != f.fonema && soma_[i] > soma_[outro]) outro = i;
    f.alternativa = static_cast<std::uint8_t>(outro);
    const float folga = (soma_[f.fonema] - soma_[outro]) / static_cast<float>(f.duracao);
    f.confianca = 1 / (1 + std::exp(-(modelo_->escala * folga + modelo_->base)));
    return f;
}

std::optional<FonemaOuvido> Reconhecedor::encerrar() noexcept {
    auto f = fechar();
    reiniciar();
    return f;
}

} // namespace vozcore
