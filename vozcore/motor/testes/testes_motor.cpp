// Os sinais daqui são gerados por fórmula, com resposta conhecida. Servem para
// conferir contas e filas; não medem desempenho com voz humana.
#include "conferir.hpp"
#include "fft.hpp"
#include "fila.hpp"
#include "motor.hpp"
#include "nivel.hpp"
#include "reamostrador.hpp"

#include <algorithm>
#include <limits>
#include <random>
#include <thread>

void testes_analise();
void testes_captura();
void testes_fonemas();
void testes_palavras();

namespace {

using namespace vozcore;

void nivel_de_sinais_conhecidos() {
    // Seno de amplitude 0,5: pico -6,02 dBFS e RMS 3,01 dB abaixo.
    const auto tom = medir_nivel(seno(160, 1000, 16000, 0.5));
    CONFERIR(perto(tom.pico_dbfs, -6.02, 0.01));
    CONFERIR(perto(tom.rms_dbfs, -9.03, 0.01));
    CONFERIR(!tom.saturou);
    const auto silencio = medir_nivel(std::vector<float>(160, 0.0F));
    CONFERIR(silencio.rms_dbfs == piso_dbfs && silencio.pico_dbfs == piso_dbfs);
    CONFERIR(medir_nivel(std::vector<float>{0.0F, -1.0F}).saturou);
}

void fila_da_a_volta_e_respeita_o_limite() {
    Fila<float> fila(5);
    CONFERIR(fila.capacidade() == 8);
    std::vector<float> lido(3);
    float proximo = 0;
    float esperado = 0;
    for (int volta = 0; volta < 20; ++volta) {
        const std::vector<float> tres{proximo, proximo + 1, proximo + 2};
        CONFERIR(fila.escrever(tres) == 3);
        proximo += 3;
        CONFERIR(fila.ler(lido));
        for (const float v : lido) CONFERIR(v == esperado++);
    }
    CONFERIR(!fila.ler(lido));
    CONFERIR(fila.escrever(std::vector<float>(10, 1.0F)) == 8);
    CONFERIR(fila.livre() == 0);
    std::vector<float> tudo(20);
    CONFERIR(fila.ler_ate(tudo) == 8 && fila.ler_ate(tudo) == 0);
}

void fila_entre_duas_threads_mantem_a_ordem() {
    constexpr int total = 1'000'000; // inteiros exatos em float
    Fila<float> fila(1024);
    std::thread produtor([&fila] {
        int enviado = 0;
        std::vector<float> lote(97);
        while (enviado < total) {
            const auto n = std::min<std::size_t>(lote.size(), static_cast<std::size_t>(total - enviado));
            for (std::size_t i = 0; i < n; ++i) lote[i] = static_cast<float>(enviado + static_cast<int>(i));
            const auto aceitas = fila.escrever({lote.data(), n});
            enviado += static_cast<int>(aceitas);
            if (aceitas == 0) std::this_thread::yield();
        }
    });
    std::vector<float> lido(50);
    int recebido = 0;
    bool em_ordem = true;
    while (recebido < total) {
        if (!fila.ler(lido)) {
            std::this_thread::yield();
            continue;
        }
        for (const float v : lido) em_ordem = em_ordem && v == static_cast<float>(recebido++);
    }
    produtor.join();
    CONFERIR(em_ordem);
}

void fft_confere_com_a_definicao() {
    std::mt19937 sorteio(7);
    std::uniform_real_distribution<float> d(-1, 1);
    std::vector<std::complex<float>> x(64);
    for (auto& v : x) v = {d(sorteio), d(sorteio)};
    auto y = x;
    const Fft fft(64);
    fft.direta(y);
    double erro = 0;
    for (std::size_t k = 0; k < 64; ++k) {
        std::complex<double> soma;
        for (std::size_t n = 0; n < 64; ++n)
            soma += std::complex<double>(x[n]) *
                    std::polar(1.0, -2 * std::numbers::pi * static_cast<double>(k * n) / 64);
        erro = std::max(erro, std::abs(soma - std::complex<double>(y[k])));
    }
    CONFERIR(erro < 1e-4);
    fft.inversa(y);
    erro = 0;
    for (std::size_t n = 0; n < 64; ++n) erro = std::max<double>(erro, std::abs(x[n] - y[n]));
    CONFERIR(erro < 1e-6);
}

std::vector<float> converter(const std::vector<float>& x, std::uint32_t de, std::size_t lote) {
    Reamostrador r(de, 16000);
    std::vector<float> saida;
    std::vector<float> parte(r.maximo_de_saida(lote));
    for (std::size_t i = 0; i < x.size(); i += lote) {
        const auto n = r.processar({x.data() + i, std::min(lote, x.size() - i)}, parte);
        saida.insert(saida.end(), parte.begin(), parte.begin() + static_cast<std::ptrdiff_t>(n));
    }
    return saida;
}

void reamostragem_preserva_a_voz_e_barra_o_resto() {
    for (const std::uint32_t taxa : {8000U, 11025U, 44100U, 48000U, 96000U, 192000U}) {
        // Tons dentro da faixa da voz mantêm o nível; o ponto fixo é -9,03 dBFS.
        for (const double hz : {100.0, 1000.0, 3400.0, 7000.0}) {
            if (hz > taxa * 0.43) continue;
            const auto y = converter(seno(taxa, hz, taxa, 0.5), taxa, 441);
            CONFERIR(perto(static_cast<double>(y.size()), 16000, 1));
            CONFERIR(perto(rms_db(y, 2000), -9.03, 0.1));
        }
        // Acima de 8 kHz o som voltaria dobrado dentro da faixa: precisa sumir.
        if (taxa >= 44100) {
            const auto y = converter(seno(taxa, 9000, taxa, 0.5), taxa, 441);
            CONFERIR(rms_db(y, 2000) < -80);
        }
    }
    // O tamanho dos pedaços não pode mudar o resultado.
    const auto x = seno(44100, 440, 44100, 0.5);
    CONFERIR(converter(x, 44100, 441) == converter(x, 44100, 37));
}

void filtro_corta_graves_sem_tocar_na_voz() {
    for (const auto& [hz, minimo, maximo] :
         {std::tuple{20.0, -60.0, -18.0}, {85.0, -1.2, 0.0}, {120.0, -0.5, 0.1}, {5000.0, -0.05, 0.05}}) {
        FiltroDeGraves f;
        auto x = seno(16000, hz, 16000, 0.5);
        f.processar(x);
        const double ganho = rms_db(x, 8000) + 9.03;
        CONFERIR(ganho > minimo && ganho < maximo);
    }
}

void redutor_respeita_o_limite_de_12_db() {
    std::mt19937 sorteio(3);
    std::normal_distribution<float> d(0, 0.01F);
    RedutorDeRuido r;
    std::vector<float> antes;
    std::vector<float> depois;
    for (int q = 0; q < 300; ++q) {
        Quadro x;
        for (float& v : x) v = d(sorteio);
        if (q >= 100) antes.insert(antes.end(), x.begin(), x.end());
        r.processar(x, false);
        if (q >= 100) depois.insert(depois.end(), x.begin(), x.end());
    }
    const double queda = rms_db(antes, 0) - rms_db(depois, 0);
    CONFERIR(queda > 6 && queda < 12.1);

    // Sem ruído aprendido o sinal passa intacto, um quadro depois.
    r.reiniciar();
    const auto tom = seno(1600, 700, 16000, 0.3);
    double erro = 0;
    for (std::size_t q = 0; q < 10; ++q) {
        Quadro x;
        std::copy_n(tom.begin() + static_cast<std::ptrdiff_t>(q * 160), 160, x.begin());
        r.processar(x, true);
        for (std::size_t i = 0; i < 160 && q > 0; ++i)
            erro = std::max<double>(erro, std::abs(x[i] - tom[(q - 1) * 160 + i]));
    }
    CONFERIR(erro < 1e-5);
}

std::vector<vz_quadro> passar(Motor& motor, Entrada& entrada, const std::vector<float>& x) {
    std::vector<vz_quadro> saida;
    for (std::size_t i = 0; i < x.size(); i += 1600) {
        entrada.escrever({x.data() + i, std::min<std::size_t>(1600, x.size() - i)}, 0);
        motor.processar();
        std::vector<vz_quadro> parte(64);
        parte.resize(motor.quadros.ler_ate(parte));
        saida.insert(saida.end(), parte.begin(), parte.end());
    }
    return saida;
}

void motor_mede_marca_e_conta() {
    Motor motor;
    Entrada entrada(motor, 16000);
    motor.filtro = VZ_FILTRO_DESLIGADO;
    auto x = seno(800, 1000, 16000, 0.5);
    x[170] = std::numeric_limits<float>::quiet_NaN(); // quadro 1
    x[330] = 1.0F;                                    // quadro 2
    const auto q = passar(motor, entrada, x);
    CONFERIR(q.size() == 5);
    CONFERIR(perto(q[0].rms_dbfs, -9.03, 0.01) && q[0].saturacao == 0 && q[0].invalidas == 0);
    CONFERIR(q[1].invalidas == 1 && q[1].saturacao == 0);
    CONFERIR(q[2].saturacao == VZ_SATUROU_NA_ENTRADA && q[2].invalidas == 0);
    CONFERIR(q[3].saturacao == 0 && q[4].numero == 4 && q[4].latencia_ms == -1);

    motor.ganho_db = 12;
    const auto alto = passar(motor, entrada, seno(160, 1000, 16000, 0.5));
    CONFERIR(perto(alto[0].rms_dbfs, 2.97, 0.01));
    CONFERIR(alto[0].saturacao == VZ_SATUROU_NA_SENSIBILIDADE);
}

void desvio_constante_nao_infla_o_nivel() {
    Motor motor;
    Entrada entrada(motor, 16000);
    auto x = seno(16000, 1000, 16000, 0.01);
    for (float& v : x) v += 0.1F;
    const auto q = passar(motor, entrada, x);
    CONFERIR(perto(q.back().rms_dbfs, -43.01, 0.1));
}

void fila_cheia_vira_descontinuidade_visivel() {
    Motor motor;
    Entrada entrada(motor, 16000);
    CONFERIR(!entrada.escrever(std::vector<float>(48000, 0.1F), 0));
    const auto perdidas = motor.amostras_descartadas.load();
    CONFERIR(perdidas > 0);
    const auto feitos = motor.processar();
    CONFERIR(feitos * 160 + perdidas == 48000);
    CONFERIR(entrada.escrever(std::vector<float>(160, 0.1F), 0));
    motor.processar();
    std::vector<vz_quadro> q(1024);
    q.resize(motor.quadros.ler_ate(q));
    CONFERIR(q.back().descontinuidade == 1 && q[q.size() - 2].descontinuidade == 0);
}

void silencio_nao_eh_voz() {
    Motor motor;
    Entrada entrada(motor, 48000);
    for (const auto& q : passar(motor, entrada, std::vector<float>(48000, 0.0F))) CONFERIR(q.voz == 0);
}

} // namespace

int main() {
    nivel_de_sinais_conhecidos();
    fila_da_a_volta_e_respeita_o_limite();
    fila_entre_duas_threads_mantem_a_ordem();
    fft_confere_com_a_definicao();
    reamostragem_preserva_a_voz_e_barra_o_resto();
    filtro_corta_graves_sem_tocar_na_voz();
    redutor_respeita_o_limite_de_12_db();
    motor_mede_marca_e_conta();
    desvio_constante_nao_infla_o_nivel();
    fila_cheia_vira_descontinuidade_visivel();
    silencio_nao_eh_voz();
    testes_analise();
    testes_captura();
    testes_fonemas();
    testes_palavras();
    std::printf(falhas == 0 ? "Todos os testes passaram\n" : "%d falhas\n", falhas);
    return falhas == 0 ? 0 : 1;
}
