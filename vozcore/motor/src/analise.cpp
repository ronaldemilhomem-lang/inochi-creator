#include "analise.hpp"

#include "lote.hpp"
#include "nivel.hpp"

#include <algorithm>
#include <cmath>
#include <limits>
#include <numbers>

namespace vozcore {
namespace {

constexpr float hz_por_faixa = static_cast<float>(taxa_interna) / 512;

float potencia_em_db(float p) noexcept { return p <= 1e-12F ? piso_dbfs : 10 * std::log10(p); }

} // namespace

Fundamental Yin::estimar(std::span<const float, janela> x) noexcept {
    // Função de diferença, já normalizada pela média acumulada.
    diferenca_[0] = 1;
    float acumulada = 0;
    for (std::size_t atraso = 1; atraso < diferenca_.size(); ++atraso) {
        const std::size_t n = std::min(integracao, janela - atraso);
        const float soma = distancia2(x.data(), x.data() + atraso, n) * static_cast<float>(integracao) / static_cast<float>(n);
        acumulada += soma;
        diferenca_[atraso] = acumulada > 0 ? soma * static_cast<float>(atraso) / acumulada : 1;
    }

    // Primeiro vale abaixo do limiar; sem ele, o menor vale de todos.
    constexpr float limiar = 0.15F;
    std::size_t melhor = 0;
    for (std::size_t t = atraso_minimo; t <= atraso_maximo; ++t) {
        if (diferenca_[t] >= limiar) continue;
        while (t < atraso_maximo && diferenca_[t + 1] < diferenca_[t]) ++t;
        melhor = t;
        break;
    }
    if (melhor == 0) {
        melhor = static_cast<std::size_t>(
            std::min_element(diferenca_.begin() + atraso_minimo, diferenca_.begin() + atraso_maximo + 1) -
            diferenca_.begin());
        // Um vale quase tão fundo com atraso menor é o tom certo, uma oitava acima.
        for (std::size_t t = atraso_minimo + 1; t < melhor; ++t)
            if (diferenca_[t] < diferenca_[melhor] + 0.05F && diferenca_[t] <= diferenca_[t - 1] &&
                diferenca_[t] <= diferenca_[t + 1]) {
                melhor = t;
                break;
            }
    }

    const float valor = diferenca_[melhor];
    Fundamental f;
    f.periodicidade = std::clamp(1 - valor, 0.0F, 1.0F);
    if (valor > 0.35F) return f; // som sem vibração regular
    const float antes = diferenca_[melhor - 1];
    const float depois = diferenca_[melhor + 1];
    const float curva = antes + depois - 2 * valor;
    const float ajuste = curva > 0 ? std::clamp((antes - depois) / (2 * curva), -0.5F, 0.5F) : 0;
    f.hz = static_cast<float>(taxa_interna) / (static_cast<float>(melhor) + ajuste);
    return f;
}

Formantes::Formantes(std::uint32_t taxa) : taxa_(taxa), janela_(taxa / 20), reamostrador_(taxa_interna, taxa) {
    // Janela gaussiana, igual à do Praat, que atenua as pontas quase a zero.
    const double borda = std::exp(-12.0);
    for (std::size_t i = 0; i < janela_; ++i) {
        const double u = (static_cast<double>(i) - static_cast<double>(janela_ - 1) / 2) / static_cast<double>(janela_ + 1);
        pesos_[i] = (std::exp(-48.0 * u * u) - borda) / (1 - borda);
    }
}

void Formantes::reiniciar() noexcept {
    reamostrador_.reiniciar();
    amostras_.fill(0);
}

void Formantes::acumular(std::span<const float, amostras_por_quadro> quadro) noexcept {
    const auto n = reamostrador_.processar(quadro, convertido_);
    const auto fim = amostras_.begin() + static_cast<std::ptrdiff_t>(janela_);
    std::copy(amostras_.begin() + static_cast<std::ptrdiff_t>(n), fim, amostras_.begin());
    std::copy_n(convertido_.begin(), n, fim - static_cast<std::ptrdiff_t>(n));
}

std::array<Formante, 3> Formantes::estimar() noexcept {
    std::array<Formante, 3> saida{};
    // Pré-ênfase a partir de 50 Hz, para compensar a queda natural da voz.
    const double enfase = std::exp(-2 * std::numbers::pi * 50 / taxa_);
    std::array<double, maior_janela> f{};
    double energia = 0;
    for (std::size_t i = 1; i < janela_; ++i) {
        f[i] = (amostras_[i] - enfase * amostras_[i - 1]) * pesos_[i];
        energia += f[i] * f[i];
    }
    if (energia < 1e-10) return saida;

    // Burg: ajusta o filtro minimizando o erro nos dois sentidos do tempo.
    auto b = f;
    std::array<double, ordem + 1> a{1};
    for (int m = 1; m <= ordem; ++m) {
        double numerador = 0;
        double denominador = 0;
        for (std::size_t i = static_cast<std::size_t>(m); i < janela_; ++i) {
            numerador += f[i] * b[i - 1];
            denominador += f[i] * f[i] + b[i - 1] * b[i - 1];
        }
        if (denominador <= 0) return saida;
        const double k = -2 * numerador / denominador;
        const auto anterior = a;
        for (int i = 1; i <= m; ++i)
            a[static_cast<std::size_t>(i)] = anterior[static_cast<std::size_t>(i)] +
                                             k * anterior[static_cast<std::size_t>(m - i)];
        for (std::size_t i = janela_ - 1; i >= static_cast<std::size_t>(m); --i) {
            const double fi = f[i];
            f[i] = fi + k * b[i - 1];
            b[i] = b[i - 1] + k * fi;
        }
    }

    // Raízes por Durand-Kerner: todas ao mesmo tempo, sem precisar de palpite.
    using C = std::complex<double>;
    std::array<C, ordem> z;
    for (std::size_t i = 0; i < z.size(); ++i)
        z[i] = std::polar(0.9, 2 * std::numbers::pi * (static_cast<double>(i) + 0.35) / ordem);
    for (int volta = 0; volta < 60; ++volta) {
        double mudanca = 0;
        for (std::size_t i = 0; i < z.size(); ++i) {
            C valor = 1;
            for (int j = 1; j <= ordem; ++j) valor = valor * z[i] + a[static_cast<std::size_t>(j)];
            C produto = 1;
            for (std::size_t j = 0; j < z.size(); ++j)
                if (j != i) produto *= z[i] - z[j];
            if (std::norm(produto) < 1e-30) produto = 1e-15;
            const C passo = valor / produto;
            z[i] -= passo;
            mudanca = std::max(mudanca, std::norm(passo));
        }
        if (mudanca < 1e-14) break;
    }

    std::array<Formante, ordem> achados;
    std::size_t n = 0;
    for (const C& raiz : z) {
        if (raiz.imag() <= 0) continue;
        const double hz = std::arg(raiz) * taxa_ / (2 * std::numbers::pi);
        const double largura = -std::log(std::abs(raiz)) * taxa_ / std::numbers::pi;
        // Raízes muito largas moldam o espectro, mas não são ressonâncias.
        if (hz < 90 || hz > taxa_ / 2.0 - 50 || largura > 700) continue;
        achados[n++] = {static_cast<float>(hz), static_cast<float>(largura)};
    }
    std::sort(achados.begin(), achados.begin() + static_cast<std::ptrdiff_t>(n),
              [](const Formante& p, const Formante& q) { return p.hz < q.hz; });
    std::copy_n(achados.begin(), std::min<std::size_t>(n, 3), saida.begin());
    return saida;
}

Analisador::Analisador() {
    for (std::size_t i = 0; i < n_fft; ++i)
        pesos_[i] = static_cast<float>(
            0.5 - 0.5 * std::cos(2 * std::numbers::pi * static_cast<double>(i) / n_fft));
    reiniciar();
}

void Analisador::reiniciar() noexcept {
    amostras_.fill(0);
    graves_.fill(0);
    acima_.reiniciar();
    abaixo_.reiniciar();
    formantes_agudos_.reiniciar();
    formantes_graves_.reiniciar();
    tons_ouvidos_ = 0;
    tons_.fill(std::numeric_limits<float>::quiet_NaN());
    som_ = VZ_SOM_SILENCIO;
    quadros_do_som_ = ultima_pausa_ = 0;
    ja_falou_ = false;
}

void Analisador::processar(std::span<const float, amostras_por_quadro> quadro, vz_quadro& q) noexcept {
    std::copy(amostras_.begin() + amostras_por_quadro, amostras_.end(), amostras_.begin());
    std::copy(quadro.begin(), quadro.end(), amostras_.end() - amostras_por_quadro);
    Quadro faixa;
    std::copy(quadro.begin(), quadro.end(), faixa.begin());
    acima_.processar(faixa);
    abaixo_.processar(faixa);
    std::copy(graves_.begin() + amostras_por_quadro, graves_.end(), graves_.begin());
    std::copy(faixa.begin(), faixa.end(), graves_.end() - amostras_por_quadro);
    const auto [menor, maior] = std::minmax_element(quadro.begin(), quadro.end());
    q.onda_min = *menor;
    q.onda_max = *maior;

    espectro(q);
    formantes_agudos_.acumular(quadro);
    formantes_graves_.acumular(quadro);
    if (q.voz != 0) {
        const auto f0 = yin_.estimar(std::span(graves_).last<Yin::janela>());
        q.periodicidade = f0.periodicidade;
        q.f0_hz = f0.hz;
        if (f0.hz > 0) {
            q.hnr_db = harmonicos_e_ruido(f0.hz);
            // Média de cerca de 2 s de voz: o teto dos formantes é da pessoa, não do instante.
            tons_ouvidos_ = std::min(tons_ouvidos_ + 1, 200);
            tom_medio_ += (std::log2(f0.hz) - tom_medio_) / static_cast<float>(tons_ouvidos_);
            const auto f = (tom_medio_ < 7.37F ? formantes_graves_ : formantes_agudos_).estimar(); // 165 Hz
            for (std::size_t i = 0; i < 3; ++i) {
                q.formante_hz[i] = f[i].hz;
                q.formante_largura_hz[i] = f[i].largura_hz;
            }
            harmonicos(q);
        }
    }
    entonacao(q);
    duracao(q);
}

void Analisador::espectro(vz_quadro& q) noexcept {
    const auto x = std::span(amostras_).last<n_fft>();
    for (std::size_t i = 0; i < n_fft; ++i) espectro_[i] = x[i] * pesos_[i];
    fft_.direta(espectro_);
    // Escala em que um seno de amplitude 1 marca 0 dB no pico (média da janela: 0,5).
    constexpr float escala = 1.0F / ((n_fft / 4.0F) * (n_fft / 4.0F));
    double soma = 0;
    double momento = 0;
    for (std::size_t k = 0; k < potencia_.size(); ++k) {
        potencia_[k] = std::norm(espectro_[k]) * escala;
        soma += potencia_[k];
        momento += static_cast<double>(potencia_[k]) * static_cast<double>(k);
    }
    for (std::size_t i = 0; i < VZ_FAIXAS; ++i)
        q.espectro_db[i] = potencia_em_db(std::max(potencia_[2 * i], potencia_[2 * i + 1]));
    if (soma < 1e-11) return;
    q.centroide_hz = static_cast<float>(momento / soma) * hz_por_faixa;
    double ate = 0;
    for (std::size_t k = 0; k < potencia_.size(); ++k) {
        ate += potencia_[k];
        if (ate < 0.85 * soma) continue;
        q.corte_85_hz = static_cast<float>(k) * hz_por_faixa;
        break;
    }
    double logs = 0;
    for (std::size_t k = 1; k < potencia_.size(); ++k) logs += std::log(potencia_[k] + 1e-14);
    const double n = static_cast<double>(potencia_.size() - 1);
    q.planura = static_cast<float>(std::clamp(std::exp(logs / n) / (soma / n), 0.0, 1.0));
}

// Relação harmônico-ruído: quanto um trecho do som se parece com ele mesmo um
// período depois. Usa o som inteiro, porque o sopro da voz está nos agudos.
float Analisador::harmonicos_e_ruido(float hz) const noexcept {
    const auto x = std::span(amostras_).last<Yin::janela>();
    const auto centro = static_cast<std::size_t>(std::lround(static_cast<float>(taxa_interna) / hz));
    std::array<float, 5> r_do_atraso{};
    std::size_t melhor = 2;
    for (std::size_t i = 0; i < r_do_atraso.size(); ++i) {
        const std::size_t atraso = centro + i - 2;
        if (atraso + Yin::integracao > x.size()) break;
        const float* a = x.data();
        const float* b = a + atraso;
        const float energia = produto(a, a, Yin::integracao) * produto(b, b, Yin::integracao);
        if (energia > 0) r_do_atraso[i] = produto(a, b, Yin::integracao) / std::sqrt(energia);
        if (i > 0 && i < 4 && r_do_atraso[i] > r_do_atraso[melhor]) melhor = i;
    }
    // O período quase nunca é um número inteiro de amostras: o topo da parábola
    // que passa pelos três pontos corrige a diferença.
    const float antes = r_do_atraso[melhor - 1];
    const float depois = r_do_atraso[melhor + 1];
    const float curva = antes + depois - 2 * r_do_atraso[melhor];
    const float topo = r_do_atraso[melhor] - (curva < 0 ? (antes - depois) * (antes - depois) / (8 * curva) : 0);
    const float r = std::clamp(topo, 0.01F, 0.9999F);
    return 10 * std::log10(r / (1 - r));
}

void Analisador::harmonicos(vz_quadro& q) const noexcept {
    for (std::size_t h = 1; h <= VZ_HARMONICOS; ++h) {
        const float hz = q.f0_hz * static_cast<float>(h);
        if (hz >= 7500) {
            q.harmonico_db[h - 1] = piso_dbfs;
            continue;
        }
        // Maior valor na vizinhança: a janela espalha cada harmônico por ±2 faixas.
        const auto k = static_cast<std::size_t>(std::lround(hz / hz_por_faixa));
        float maior = 0;
        for (std::size_t i = k > 0 ? k - 1 : 0; i <= k + 1; ++i) maior = std::max(maior, potencia_[i]);
        q.harmonico_db[h - 1] = potencia_em_db(maior);
    }
}

void Analisador::entonacao(vz_quadro& q) noexcept {
    tons_[posicao_] = q.f0_hz > 0 ? 12 * std::log2(q.f0_hz / 100)
                                  : std::numeric_limits<float>::quiet_NaN();
    posicao_ = (posicao_ + 1) % tons_.size();
    if (q.f0_hz <= 0) return;
    // Mediana das inclinações entre pares (Theil-Sen): um erro de oitava isolado
    // não vira uma subida ou descida falsa.
    std::array<float, n_tons> y;
    for (std::size_t i = 0; i < y.size(); ++i) y[i] = tons_[(posicao_ + i) % y.size()];
    std::array<float, n_tons * (n_tons - 1) / 2> inclinacoes;
    std::size_t n = 0;
    int validos = 0;
    for (std::size_t i = 0; i < y.size(); ++i) {
        if (std::isnan(y[i])) continue;
        ++validos;
        for (std::size_t j = i + 1; j < y.size(); ++j)
            if (!std::isnan(y[j])) inclinacoes[n++] = (y[j] - y[i]) / (static_cast<float>(j - i) * 0.01F);
    }
    if (validos < 15) return; // menos de 150 ms de voz não diz a direção
    const auto meio = inclinacoes.begin() + static_cast<std::ptrdiff_t>(n / 2);
    std::nth_element(inclinacoes.begin(), meio, inclinacoes.begin() + static_cast<std::ptrdiff_t>(n));
    q.inclinacao_st_s = *meio;
    q.entonacao = *meio > 8 ? VZ_ENTONACAO_SUBINDO : *meio < -8 ? VZ_ENTONACAO_DESCENDO : VZ_ENTONACAO_ESTAVEL;
}

void Analisador::duracao(vz_quadro& q) noexcept {
    const std::uint32_t som = q.voz == 0       ? VZ_SOM_SILENCIO
                              : q.f0_hz > 0    ? VZ_SOM_VOZEADO
                                               : VZ_SOM_NAO_VOZEADO;
    if (som != som_) {
        if (som_ == VZ_SOM_SILENCIO && ja_falou_ && quadros_do_som_ >= 20) ultima_pausa_ = quadros_do_som_ * 10;
        som_ = som;
        quadros_do_som_ = 0;
    }
    ++quadros_do_som_;
    ja_falou_ = ja_falou_ || som != VZ_SOM_SILENCIO;
    q.som = som_;
    q.duracao_ms = quadros_do_som_ * 10;
    // Menos de 200 ms costuma ser a oclusão de uma plosiva, não uma pausa.
    q.em_pausa = som_ == VZ_SOM_SILENCIO && ja_falou_ && quadros_do_som_ >= 20 ? 1 : 0;
    q.ultima_pausa_ms = ultima_pausa_;
}

} // namespace vozcore
