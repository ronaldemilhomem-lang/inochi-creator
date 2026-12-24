// Sinais de referência com resposta conhecida. A comparação com voz real fica
// em validacao/analise_contra_praat.py.
#include "analise.hpp"
#include "conferir.hpp"
#include "nivel.hpp"
#include "voz.hpp"

#include <algorithm>
#include <functional>
#include <random>

namespace {

using namespace vozcore;

// Trem de pulsos com a frequência dada, passado por ressonâncias em cascata.
std::vector<float> vogal(std::size_t n, const std::function<double(double)>& hz,
                         const std::vector<std::pair<double, double>>& ressonancias) {
    std::vector<double> x(n);
    double fase = 0;
    for (std::size_t i = 0; i < n; ++i) {
        fase += hz(static_cast<double>(i) / taxa_interna) / taxa_interna;
        if (fase >= 1) {
            fase -= 1;
            x[i] = 1;
        }
    }
    // A voz cai 12 dB por oitava na glote e ganha 6 dB na boca.
    double anterior = 0;
    for (double& v : x) v = anterior = v + 0.97 * anterior;
    for (const auto& [centro, largura] : ressonancias) {
        const double r = std::exp(-std::numbers::pi * largura / taxa_interna);
        const double c = 2 * r * std::cos(2 * std::numbers::pi * centro / taxa_interna);
        double y1 = 0;
        double y2 = 0;
        for (double& v : x) {
            const double y = v + c * y1 - r * r * y2;
            y2 = y1;
            v = y1 = y;
        }
    }
    double maior = 0;
    for (const double v : x) maior = std::max(maior, std::abs(v));
    std::vector<float> saida(n);
    std::transform(x.begin(), x.end(), saida.begin(), [&](double v) { return static_cast<float>(v / maior * 0.5); });
    return saida;
}

std::vector<vz_quadro> analisar(const std::vector<float>& x, const std::vector<bool>& voz = {}) {
    Analisador a;
    std::vector<vz_quadro> saida;
    for (std::size_t i = 0; i + 160 <= x.size(); i += 160) {
        vz_quadro q{};
        q.voz = voz.empty() || voz[i / 160] ? 1 : 0;
        a.processar(std::span<const float, 160>(x.data() + i, 160), q);
        saida.push_back(q);
    }
    return saida;
}

void yin_acerta_a_frequencia() {
    for (const double hz : {70.0, 110.0, 142.0, 220.0, 350.0, 500.0}) {
        for (const auto& x : {seno(8000, hz, 16000, 0.3),
                              vogal(8000, [hz](double) { return hz; }, {{700, 80}, {1300, 90}, {2500, 120}})}) {
            const auto q = analisar(x);
            for (std::size_t i = 10; i < q.size(); ++i) CONFERIR(perto(q[i].f0_hz, hz, hz * 0.01));
            CONFERIR(q.back().periodicidade > 0.9F && q.back().hnr_db > 10);
        }
    }
    std::mt19937 sorteio(5);
    std::normal_distribution<float> d(0, 0.1F);
    std::vector<float> ruido(16000);
    for (float& v : ruido) v = d(sorteio);
    for (const auto& q : analisar(ruido)) CONFERIR(q.f0_hz == 0 && q.formante_hz[0] == 0);
}

void lpc_acha_os_formantes() {
    // Centros típicos das vogais /a/, /i/, /u/ e /e/.
    const std::vector<std::vector<std::pair<double, double>>> casos{
        {{750, 80}, {1300, 90}, {2550, 120}, {3500, 150}, {4500, 200}},
        {{300, 60}, {2250, 100}, {3000, 120}, {3600, 150}, {4600, 200}},
        {{320, 60}, {800, 80}, {2300, 120}, {3400, 150}, {4500, 200}},
        {{420, 70}, {2000, 100}, {2700, 120}, {3500, 150}, {4500, 200}}};
    for (const auto& caso : casos) {
        const auto q = analisar(vogal(8000, [](double) { return 120.0; }, caso)).back();
        for (std::size_t i = 0; i < 3; ++i)
            CONFERIR(perto(q.formante_hz[i], caso[i].first, std::max(40.0, caso[i].first * 0.06)));
    }
}

void espectro_harmonicos_e_timbre() {
    auto q = analisar(seno(8000, 1000, 16000, 0.5)).back();
    const auto pico = std::max_element(std::begin(q.espectro_db), std::end(q.espectro_db));
    CONFERIR(pico - std::begin(q.espectro_db) == 16); // faixa de 1000 a 1062,5 Hz
    CONFERIR(perto(*pico, -6.02, 0.1));
    CONFERIR(perto(q.centroide_hz, 1000, 5) && q.planura < 0.01F);

    // Dois harmônicos com 12 dB de diferença.
    auto x = seno(8000, 200, 16000, 0.4);
    const auto segundo = seno(8000, 400, 16000, 0.1);
    std::transform(x.begin(), x.end(), segundo.begin(), x.begin(), std::plus<>());
    q = analisar(x).back();
    CONFERIR(perto(q.harmonico_db[0] - q.harmonico_db[1], 12.04, 1.5));
    CONFERIR(q.harmonico_db[2] < q.harmonico_db[1] - 30);
}

void entonacao_segue_a_direcao() {
    const std::vector<std::pair<double, double>> a{{750, 80}, {1300, 90}, {2550, 120}};
    const auto subida = analisar(vogal(9600, [](double t) { return 120 * std::exp2(t * 20 / 12); }, a)).back();
    const auto descida = analisar(vogal(9600, [](double t) { return 200 * std::exp2(-t * 20 / 12); }, a)).back();
    const auto reta = analisar(vogal(9600, [](double) { return 150.0; }, a)).back();
    CONFERIR(subida.entonacao == VZ_ENTONACAO_SUBINDO && perto(subida.inclinacao_st_s, 20, 1.5));
    CONFERIR(descida.entonacao == VZ_ENTONACAO_DESCENDO && perto(descida.inclinacao_st_s, -20, 1.5));
    CONFERIR(reta.entonacao == VZ_ENTONACAO_ESTAVEL);
}

void duracao_e_pausa() {
    const auto x = vogal(16000, [](double) { return 150.0; }, {{700, 80}});
    std::vector<bool> voz(100, true);
    std::fill(voz.begin() + 40, voz.begin() + 70, false); // 300 ms de silêncio
    std::fill(voz.begin() + 80, voz.begin() + 90, false); // 100 ms: curto demais
    const auto q = analisar(x, voz);
    CONFERIR(q[39].som == VZ_SOM_VOZEADO);
    CONFERIR(q[40].som == VZ_SOM_SILENCIO && q[40].duracao_ms == 10 && q[40].em_pausa == 0);
    CONFERIR(q[58].em_pausa == 0 && q[59].em_pausa == 1 && q[69].duracao_ms == 300);
    CONFERIR(q[70].ultima_pausa_ms == 300 && q[70].em_pausa == 0);
    CONFERIR(q[95].ultima_pausa_ms == 300);
}

std::vector<float> chiado(std::size_t n, float desvio) {
    std::mt19937 sorteio(9);
    std::normal_distribution<float> d(0, desvio);
    std::vector<float> x(n);
    for (float& v : x) v = d(sorteio);
    return x;
}

std::vector<bool> detectar(const std::vector<float>& x) {
    DetectorDeVoz detector;
    std::vector<bool> saida;
    for (std::size_t i = 0; i + 160 <= x.size(); i += 160) {
        const std::span<const float, 160> q(x.data() + i, 160);
        saida.push_back(detector.processar(q, medir_nivel(q).rms_dbfs));
    }
    return saida;
}

std::ptrdiff_t com_voz(const std::vector<bool>& v, std::size_t de, std::size_t ate) {
    return std::count(v.begin() + static_cast<std::ptrdiff_t>(de), v.begin() + static_cast<std::ptrdiff_t>(ate), true);
}

void voz_nao_depende_do_volume() {
    // 1 s de fundo, 10 s de vogal sustentada e 1 s de fundo.
    auto x = chiado(16000 * 12, 0.0005F);
    const auto a = vogal(16000 * 10, [](double t) { return 150 + 4 * std::sin(30 * t); }, {{750, 80}, {1300, 90}, {2550, 120}});
    std::transform(a.begin(), a.end(), x.begin() + 16000, x.begin() + 16000, std::plus<>());
    for (const float ganho : {1.0F, 0.1F, 0.02F}) {
        auto y = x;
        for (float& v : y) v *= ganho;
        const auto v = detectar(y);
        CONFERIR(com_voz(v, 0, 100) == 0);
        CONFERIR(com_voz(v, 105, 1100) == 995); // a nota longa não vira fundo
        CONFERIR(com_voz(v, 1115, 1200) == 0);
    }
}

void ruido_depois_do_botao_de_mudo_nao_eh_voz() {
    auto x = chiado(16000 * 8, 0.003F);
    std::fill_n(x.begin(), 16000 * 5, 0.0F);
    CONFERIR(com_voz(detectar(x), 0, 800) == 0);
    std::fill(x.begin() + 16000 * 6, x.begin() + 16000 * 7, 0.0F); // de novo, com o fundo já conhecido
    CONFERIR(com_voz(detectar(x), 0, 800) == 0);
}

void o_tom_resiste_a_ruido_e_zumbido() {
    auto x = vogal(16000, [](double) { return 180.0; }, {{700, 80}, {1300, 90}, {2500, 120}});
    const auto r = chiado(x.size(), 0.02F);
    const auto z = seno(x.size(), 60, 16000, 0.05);
    for (std::size_t i = 0; i < x.size(); ++i) x[i] += r[i] + z[i];
    const auto q = analisar(x);
    for (std::size_t i = 10; i < q.size(); ++i) CONFERIR(perto(q[i].f0_hz, 180, 4));
}

void sopro_diminui_os_harmonicos() {
    const auto limpa = vogal(16000, [](double) { return 150.0; }, {{700, 80}, {1300, 90}});
    auto soprada = limpa;
    const double potencia = std::pow(10, rms_db(limpa, 0) / 10);
    const auto r = chiado(limpa.size(), static_cast<float>(std::sqrt(potencia / 10))); // 10 dB abaixo
    std::transform(r.begin(), r.end(), soprada.begin(), soprada.begin(), std::plus<>());
    CONFERIR(analisar(limpa).back().hnr_db > 20);
    CONFERIR(perto(analisar(soprada).back().hnr_db, 10, 1.5));
}

void vozes_graves_e_agudas_usam_tetos_diferentes() {
    // A mesma vogal em gargantas de tamanhos diferentes.
    for (const auto& [hz, escala] : {std::pair{100.0, 0.95}, std::pair{220.0, 1.12}}) {
        const std::vector<std::pair<double, double>> f{
            {600 * escala, 80}, {1200 * escala, 90}, {2500 * escala, 120}, {3500 * escala, 160}, {4400 * escala, 200}};
        const auto q = analisar(vogal(16000, [hz = hz](double) { return hz; }, f)).back();
        for (std::size_t i = 0; i < 3; ++i) CONFERIR(perto(q.formante_hz[i], f[i].first, f[i].first * 0.08));
    }
}

} // namespace

void testes_analise() {
    voz_nao_depende_do_volume();
    ruido_depois_do_botao_de_mudo_nao_eh_voz();
    o_tom_resiste_a_ruido_e_zumbido();
    sopro_diminui_os_harmonicos();
    vozes_graves_e_agudas_usam_tetos_diferentes();
    yin_acerta_a_frequencia();
    lpc_acha_os_formantes();
    espectro_harmonicos_e_timbre();
    entonacao_segue_a_direcao();
    duracao_e_pausa();
}
