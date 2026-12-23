#include "vozcore/vozcore.h"

#include "fila.hpp"
#include "nivel.hpp"

#include <atomic>
#include <new>
#include <vector>

#if defined(_MSC_VER)
#pragma warning(disable : 4324) // preenchimento pedido por alignas na fila
#endif

struct vz_motor {
    explicit vz_motor(std::uint32_t taxa)
        : fila(taxa), bloco(taxa / 100) {} // fila de pelo menos 1 s; bloco de 10 ms

    vozcore::Fila fila;
    std::vector<float> bloco;
    std::atomic<std::uint64_t> descartadas{0};
    std::uint64_t medidos = 0;
    vz_nivel ultimo{};
};

extern "C" {

uint32_t vz_versao_abi(void) { return VZ_VERSAO_ABI; }

const char* vz_versao(void) { return VOZCORE_VERSAO; }

vz_status vz_criar(uint32_t taxa_hz, vz_motor** saida) {
    if (saida == nullptr) return VZ_ARGUMENTO_INVALIDO;
    *saida = nullptr;
    if (taxa_hz < 8000 || taxa_hz > 192000) return VZ_ARGUMENTO_INVALIDO;
    try {
        *saida = new vz_motor(taxa_hz);
    } catch (const std::bad_alloc&) {
        return VZ_SEM_MEMORIA;
    }
    return VZ_OK;
}

void vz_destruir(vz_motor* motor) { delete motor; }

vz_status vz_alimentar(vz_motor* motor, const float* amostras, uint32_t quantidade,
                       uint32_t* aceitas) {
    if (aceitas != nullptr) *aceitas = 0;
    if (motor == nullptr || (amostras == nullptr && quantidade != 0)) return VZ_ARGUMENTO_INVALIDO;
    if (quantidade == 0) return VZ_OK;
    const auto n = static_cast<uint32_t>(motor->fila.escrever({amostras, quantidade}));
    motor->descartadas.fetch_add(quantidade - n, std::memory_order_relaxed);
    if (aceitas != nullptr) *aceitas = n;
    return VZ_OK;
}

vz_status vz_processar(vz_motor* motor, uint32_t* blocos) {
    if (blocos != nullptr) *blocos = 0;
    if (motor == nullptr) return VZ_ARGUMENTO_INVALIDO;
    // O limite impede que um produtor rápido prenda esta chamada para sempre.
    const auto limite = motor->fila.capacidade() / motor->bloco.size();
    uint32_t feitos = 0;
    while (feitos < limite && motor->fila.ler(motor->bloco)) {
        const auto nivel = vozcore::medir_nivel(motor->bloco);
        motor->ultimo = {motor->medidos++, nivel.rms_dbfs, nivel.pico_dbfs,
                         nivel.saturou ? 1U : 0U, nivel.invalidas};
        ++feitos;
    }
    if (blocos != nullptr) *blocos = feitos;
    return VZ_OK;
}

vz_status vz_ler_nivel(const vz_motor* motor, vz_nivel* saida) {
    if (motor == nullptr || saida == nullptr) return VZ_ARGUMENTO_INVALIDO;
    if (motor->medidos == 0) return VZ_SEM_DADOS;
    *saida = motor->ultimo;
    return VZ_OK;
}

uint64_t vz_descartadas(const vz_motor* motor) {
    return motor == nullptr ? 0 : motor->descartadas.load(std::memory_order_relaxed);
}

} // extern "C"
