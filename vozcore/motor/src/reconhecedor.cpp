#include "reconhecedor.hpp"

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
        !ler(modelo->precisao, e * m * d) || !ler(calibracao, 2) || f.peek() != std::ifstream::traits_type::eof())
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
    return modelo;
}

void ModeloFonetico::projetar(std::span<const float> emenda, std::span<float> x) const noexcept {
    for (std::size_t i = 0; i < dimensao; ++i) {
        float soma = -desvio[i];
        const float* linha = projecao.data() + i * emenda.size();
        for (std::size_t j = 0; j < emenda.size(); ++j) soma += linha[j] * emenda[j];
        x[i] = soma;
    }
}

void ModeloFonetico::pontuar(std::span<const float> x, std::span<float> logs) const noexcept {
    for (std::size_t e = 0; e < estados; ++e) {
        std::array<float, 64> c;
        float maior = -std::numeric_limits<float>::infinity();
        for (std::size_t m = 0; m < misturas; ++m) {
            const std::size_t k = e * misturas + m;
            const float* u = media.data() + k * dimensao;
            const float* p = precisao.data() + k * dimensao;
            float soma = 0;
            for (std::size_t i = 0; i < dimensao; ++i) {
                const float d = x[i] - u[i];
                soma += d * d * p[i];
            }
            c[m] = constante[k] - 0.5F * soma;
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
    maior = *std::max_element(nova_.begin(), nova_.end());
    for (std::size_t s = 0; s < nova_.size(); ++s) nota_[s] = nova_[s] - maior;

    if (t < atraso) return std::nullopt;
    auto s = static_cast<std::size_t>(std::max_element(nota_.begin(), nota_.end()) - nota_.begin());
    for (std::uint64_t i = t; i > t - atraso; --i) s = passos_[i % historico].volta[s];
    return decidir(t - atraso, s);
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
