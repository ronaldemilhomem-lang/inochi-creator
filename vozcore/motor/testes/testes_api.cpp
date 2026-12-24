// Passa só pela ABI, como um programa de fora.
#include "conferir.hpp"
#include "vozcore/vozcore.h"

#include <chrono>
#include <cstring>
#include <limits>
#include <thread>

namespace {

void recusa_argumentos_invalidos() {
    vz_motor* motor = nullptr;
    uint32_t n = 0;
    CONFERIR(vz_criar(7999, &motor) == VZ_ARGUMENTO_INVALIDO && motor == nullptr);
    CONFERIR(vz_criar(192001, &motor) == VZ_ARGUMENTO_INVALIDO);
    CONFERIR(vz_criar(48000, nullptr) == VZ_ARGUMENTO_INVALIDO);
    CONFERIR(vz_alimentar(nullptr, nullptr, 0) == VZ_ARGUMENTO_INVALIDO);
    CONFERIR(vz_processar(nullptr, nullptr) == VZ_ARGUMENTO_INVALIDO);
    CONFERIR(vz_ler_quadros(nullptr, nullptr, 0, &n) == VZ_ARGUMENTO_INVALIDO);
    CONFERIR(vz_listar_microfones(nullptr, 1, &n) == VZ_ARGUMENTO_INVALIDO);
    CONFERIR(vz_iniciar_captura(nullptr, nullptr) == VZ_ARGUMENTO_INVALIDO);
    CONFERIR(vz_amostras_descartadas(nullptr) == 0);
    vz_destruir(nullptr);

    CONFERIR(vz_criar(44100, &motor) == VZ_OK);
    CONFERIR(vz_alimentar(motor, nullptr, 1) == VZ_ARGUMENTO_INVALIDO);
    CONFERIR(vz_definir_sensibilidade(motor, 41) == VZ_ARGUMENTO_INVALIDO);
    CONFERIR(vz_definir_sensibilidade(motor, std::numeric_limits<float>::quiet_NaN()) == VZ_ARGUMENTO_INVALIDO);
    CONFERIR(vz_definir_filtro(motor, 3) == VZ_ARGUMENTO_INVALIDO);
    CONFERIR(vz_definir_rigor_da_voz(motor, 4) == VZ_ARGUMENTO_INVALIDO);
    CONFERIR(vz_pausar_captura(motor, 1) == VZ_SEM_DADOS);
    vz_quadro q;
    CONFERIR(vz_ler_quadros(motor, &q, 1, &n) == VZ_SEM_DADOS && n == 0);
    vz_destruir(motor);
}

void captura_abre_ou_avisa() {
    uint32_t total = 0;
    vz_microfone lista[8];
    const auto status = vz_listar_microfones(lista, 8, &total);
    std::printf("Microfones neste computador: %u (status %d)\n", total, status);
    vz_motor* motor = nullptr;
    CONFERIR(vz_criar(16000, &motor) == VZ_OK);
    const auto inicio = vz_iniciar_captura(motor, nullptr);
#if defined(_WIN32)
    CONFERIR(status == VZ_OK && inicio == VZ_OK);
    CONFERIR(vz_iniciar_captura(motor, nullptr) == VZ_OCUPADO);
    CONFERIR(vz_processar(motor, nullptr) == VZ_OCUPADO);
    std::this_thread::sleep_for(std::chrono::milliseconds(1500));
    vz_captura c;
    CONFERIR(vz_estado_da_captura(motor, &c) == VZ_OK);
    std::printf("Estado %u, taxa %u Hz, erro 0x%08X\n", c.estado, c.taxa_hz, static_cast<unsigned>(c.ultimo_erro));
    // Sem microfone, precisa continuar tentando e dizer o motivo.
    if (total == 0) CONFERIR(c.estado == VZ_CAPTURA_RECONECTANDO && c.ultimo_erro != 0);
#else
    CONFERIR(status == VZ_NAO_DISPONIVEL && inicio == VZ_NAO_DISPONIVEL);
#endif
    CONFERIR(vz_parar_captura(motor) == VZ_OK);
    CONFERIR(vz_processar(motor, nullptr) == VZ_OK);
    vz_destruir(motor);
}

} // namespace

int main() {
    recusa_argumentos_invalidos();
    captura_abre_ou_avisa();
    std::printf(falhas == 0 ? "ABI: todos os testes passaram\n" : "ABI: %d falhas\n", falhas);
    return falhas == 0 ? 0 : 1;
}
