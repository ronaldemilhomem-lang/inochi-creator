// Os sinais daqui são gerados por fórmula, com resposta conhecida. Servem para
// conferir contas e filas; não medem desempenho com voz humana.
#include "fila.hpp"
#include "nivel.hpp"
#include "vozcore/vozcore.h"

#include <algorithm>
#include <cmath>
#include <cstdio>
#include <limits>
#include <numbers>
#include <thread>
#include <vector>

#if defined(_MSC_VER)
#pragma warning(disable : 4324)
#endif

namespace {

int falhas = 0;

void conferir(bool certo, const char* texto, int linha) {
    if (certo) return;
    ++falhas;
    std::printf("FALHOU linha %d: %s\n", linha, texto);
}
#define CONFERIR(x) conferir((x), #x, __LINE__)

bool perto(float a, float b, float tolerancia) { return std::abs(a - b) <= tolerancia; }

std::vector<float> seno(std::size_t n, double hz, double taxa, double amplitude) {
    std::vector<float> v(n);
    for (std::size_t i = 0; i < n; ++i)
        v[i] = static_cast<float>(
            amplitude * std::sin(2 * std::numbers::pi * hz * static_cast<double>(i) / taxa));
    return v;
}

void nivel_de_sinais_conhecidos() {
    // Seno de amplitude 0,5: pico -6,02 dBFS e RMS 3,01 dB abaixo.
    const auto tom = vozcore::medir_nivel(seno(480, 1000, 48000, 0.5));
    CONFERIR(perto(tom.pico_dbfs, -6.02F, 0.01F));
    CONFERIR(perto(tom.rms_dbfs, -9.03F, 0.01F));
    CONFERIR(!tom.saturou);

    const auto silencio = vozcore::medir_nivel(std::vector<float>(480, 0.0F));
    CONFERIR(silencio.rms_dbfs == vozcore::piso_dbfs);
    CONFERIR(silencio.pico_dbfs == vozcore::piso_dbfs);

    CONFERIR(vozcore::medir_nivel(std::vector<float>{0.0F, -1.0F}).saturou);

    const std::vector<float> ruins{0.5F, std::numeric_limits<float>::quiet_NaN(),
                                   -std::numeric_limits<float>::infinity(), 0.5F};
    const auto medido = vozcore::medir_nivel(ruins);
    CONFERIR(medido.invalidas == 2);
    CONFERIR(std::isfinite(medido.rms_dbfs));
    CONFERIR(!medido.saturou);
}

void fila_da_a_volta_e_respeita_o_limite() {
    vozcore::Fila fila(5);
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
    CONFERIR(fila.escrever(std::vector<float>(1, 1.0F)) == 0);
}

void fila_entre_duas_threads_mantem_a_ordem() {
    constexpr int total = 1'000'000; // inteiros exatos em float
    vozcore::Fila fila(1024);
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

void api_mede_blocos_e_conta_perdas() {
    vz_motor* motor = nullptr;
    CONFERIR(vz_criar(48000, &motor) == VZ_OK);
    if (motor == nullptr) return;
    vz_nivel nivel{};
    CONFERIR(vz_ler_nivel(motor, &nivel) == VZ_SEM_DADOS);

    // 1,5 bloco: só o completo é medido; a metade espera o resto.
    const auto tom = seno(720, 1000, 48000, 0.5);
    uint32_t aceitas = 0;
    uint32_t blocos = 0;
    CONFERIR(vz_alimentar(motor, tom.data(), 720, &aceitas) == VZ_OK && aceitas == 720);
    CONFERIR(vz_processar(motor, &blocos) == VZ_OK && blocos == 1);
    CONFERIR(vz_ler_nivel(motor, &nivel) == VZ_OK && nivel.bloco == 0);
    CONFERIR(perto(nivel.pico_dbfs, -6.02F, 0.01F));
    CONFERIR(vz_alimentar(motor, tom.data(), 240, nullptr) == VZ_OK);
    CONFERIR(vz_processar(motor, &blocos) == VZ_OK && blocos == 1);
    CONFERIR(vz_ler_nivel(motor, &nivel) == VZ_OK && nivel.bloco == 1);

    const std::vector<float> demais(70000, 0.0F);
    CONFERIR(vz_alimentar(motor, demais.data(), 70000, &aceitas) == VZ_OK);
    CONFERIR(aceitas == 65536);
    CONFERIR(vz_descartadas(motor) == 70000 - 65536);
    vz_destruir(motor);
}

void api_recusa_argumentos_invalidos() {
    vz_motor* motor = nullptr;
    CONFERIR(vz_versao_abi() == VZ_VERSAO_ABI);
    CONFERIR(vz_criar(7999, &motor) == VZ_ARGUMENTO_INVALIDO && motor == nullptr);
    CONFERIR(vz_criar(192001, &motor) == VZ_ARGUMENTO_INVALIDO);
    CONFERIR(vz_criar(48000, nullptr) == VZ_ARGUMENTO_INVALIDO);
    CONFERIR(vz_alimentar(nullptr, nullptr, 0, nullptr) == VZ_ARGUMENTO_INVALIDO);
    CONFERIR(vz_processar(nullptr, nullptr) == VZ_ARGUMENTO_INVALIDO);
    CONFERIR(vz_ler_nivel(nullptr, nullptr) == VZ_ARGUMENTO_INVALIDO);
    CONFERIR(vz_descartadas(nullptr) == 0);
    vz_destruir(nullptr);
    CONFERIR(vz_criar(16000, &motor) == VZ_OK);
    CONFERIR(vz_alimentar(motor, nullptr, 1, nullptr) == VZ_ARGUMENTO_INVALIDO);
    CONFERIR(vz_alimentar(motor, nullptr, 0, nullptr) == VZ_OK);
    vz_destruir(motor);
}

} // namespace

int main() {
    nivel_de_sinais_conhecidos();
    fila_da_a_volta_e_respeita_o_limite();
    fila_entre_duas_threads_mantem_a_ordem();
    api_mede_blocos_e_conta_perdas();
    api_recusa_argumentos_invalidos();
    std::printf(falhas == 0 ? "5 grupos de teste passaram\n" : "Houve falhas\n");
    return falhas == 0 ? 0 : 1;
}
