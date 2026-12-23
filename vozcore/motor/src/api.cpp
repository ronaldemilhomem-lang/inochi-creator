#include "captura.hpp"
#include "motor.hpp"
#include "vozcore/vozcore.h"

#include <algorithm>
#include <cmath>
#include <memory>
#include <mutex>
#include <new>
#include <string>
#include <system_error>
#include <vector>

struct vz_motor {
    explicit vz_motor(std::uint32_t taxa) : entrada(motor, taxa) {}

    vozcore::Motor motor;
    vozcore::Entrada entrada;
    mutable std::mutex trava; // protege só a troca do objeto de captura
    std::unique_ptr<vozcore::Captura> captura;
};

namespace {

template <typename F>
vz_status proteger(F&& f) noexcept {
    try {
        return f();
    } catch (const std::bad_alloc&) {
        return VZ_SEM_MEMORIA;
    } catch (...) {
        return VZ_ERRO_DO_SISTEMA;
    }
}

bool capturando(const vz_motor* m) {
    const std::lock_guard guarda(m->trava);
    return m->captura != nullptr;
}

} // namespace

extern "C" {

uint32_t vz_versao_abi(void) { return VZ_VERSAO_ABI; }

const char* vz_versao(void) { return VOZCORE_VERSAO; }

vz_status vz_criar(uint32_t taxa_hz, vz_motor** saida) {
    if (saida == nullptr) return VZ_ARGUMENTO_INVALIDO;
    *saida = nullptr;
    if (taxa_hz < 8000 || taxa_hz > 192000) return VZ_ARGUMENTO_INVALIDO;
    return proteger([&] {
        *saida = new vz_motor(taxa_hz);
        return VZ_OK;
    });
}

void vz_destruir(vz_motor* motor) { delete motor; }

vz_status vz_definir_sensibilidade(vz_motor* motor, float ganho_db) {
    if (motor == nullptr || !(ganho_db >= -20 && ganho_db <= 40)) return VZ_ARGUMENTO_INVALIDO;
    motor->motor.ganho_db = ganho_db;
    return VZ_OK;
}

vz_status vz_definir_filtro(vz_motor* motor, uint32_t filtro) {
    if (motor == nullptr || filtro > VZ_FILTRO_RUIDO) return VZ_ARGUMENTO_INVALIDO;
    motor->motor.filtro = filtro;
    return VZ_OK;
}

vz_status vz_definir_rigor_da_voz(vz_motor* motor, uint32_t rigor) {
    if (motor == nullptr || rigor > 3) return VZ_ARGUMENTO_INVALIDO;
    motor->motor.rigor = rigor;
    return VZ_OK;
}

vz_status vz_alimentar(vz_motor* motor, const float* amostras, uint32_t quantidade) {
    if (motor == nullptr || (amostras == nullptr && quantidade != 0)) return VZ_ARGUMENTO_INVALIDO;
    return proteger([&] {
        if (capturando(motor)) return VZ_OCUPADO;
        if (quantidade == 0) return VZ_OK;
        return motor->entrada.escrever({amostras, quantidade}, 0) ? VZ_OK : VZ_FILA_CHEIA;
    });
}

vz_status vz_processar(vz_motor* motor, uint32_t* quadros) {
    if (quadros != nullptr) *quadros = 0;
    if (motor == nullptr) return VZ_ARGUMENTO_INVALIDO;
    return proteger([&] {
        if (capturando(motor)) return VZ_OCUPADO;
        const auto n = motor->motor.processar();
        if (quadros != nullptr) *quadros = n;
        return VZ_OK;
    });
}

vz_status vz_listar_microfones(vz_microfone* saida, uint32_t maximo, uint32_t* total) {
    if (total == nullptr || (saida == nullptr && maximo != 0)) return VZ_ARGUMENTO_INVALIDO;
    *total = 0;
    return proteger([&] {
        std::vector<vz_microfone> lista;
        const auto status = vozcore::listar_microfones(lista);
        *total = static_cast<uint32_t>(lista.size());
        std::copy_n(lista.begin(), std::min<std::size_t>(lista.size(), maximo), saida);
        return status;
    });
}

vz_status vz_iniciar_captura(vz_motor* motor, const char* id) {
    if (motor == nullptr) return VZ_ARGUMENTO_INVALIDO;
    if (!vozcore::captura_disponivel()) return VZ_NAO_DISPONIVEL;
    return proteger([&] {
        const std::lock_guard guarda(motor->trava);
        if (motor->captura) return VZ_OCUPADO;
        motor->captura = std::make_unique<vozcore::Captura>(
            motor->motor, vozcore::abrir_microfone(id == nullptr ? "" : id));
        return VZ_OK;
    });
}

vz_status vz_pausar_captura(vz_motor* motor, uint32_t pausar) {
    if (motor == nullptr) return VZ_ARGUMENTO_INVALIDO;
    return proteger([&] {
        const std::lock_guard guarda(motor->trava);
        if (!motor->captura) return VZ_SEM_DADOS;
        motor->captura->pausar(pausar != 0);
        return VZ_OK;
    });
}

vz_status vz_parar_captura(vz_motor* motor) {
    if (motor == nullptr) return VZ_ARGUMENTO_INVALIDO;
    return proteger([&] {
        const std::lock_guard guarda(motor->trava);
        motor->captura.reset();
        return VZ_OK;
    });
}

vz_status vz_estado_da_captura(const vz_motor* motor, vz_captura* saida) {
    if (motor == nullptr || saida == nullptr) return VZ_ARGUMENTO_INVALIDO;
    return proteger([&] {
        const std::lock_guard guarda(motor->trava);
        *saida = motor->captura ? motor->captura->estado() : vz_captura{};
        return VZ_OK;
    });
}

vz_status vz_carregar_modelo(vz_motor* motor, const char* caminho) {
    if (motor == nullptr || caminho == nullptr) return VZ_ARGUMENTO_INVALIDO;
    return proteger([&] {
        const std::lock_guard guarda(motor->trava);
        if (motor->captura) return VZ_OCUPADO;
        auto modelo = vozcore::ModeloFonetico::carregar(caminho);
        if (!modelo) return VZ_ARQUIVO_INVALIDO;
        motor->motor.usar_modelo(std::move(modelo));
        return VZ_OK;
    });
}

vz_status vz_definir_confianca_minima(vz_motor* motor, float minima) {
    if (motor == nullptr || !(minima >= 0 && minima <= 1)) return VZ_ARGUMENTO_INVALIDO;
    motor->motor.confianca_minima = minima;
    return VZ_OK;
}

uint32_t vz_total_de_fonemas(void) { return static_cast<uint32_t>(vozcore::fonemas.size()); }

const char* vz_simbolo_do_fonema(uint32_t codigo) {
    return codigo < vozcore::fonemas.size() ? vozcore::fonemas[codigo].simbolo : nullptr;
}

const char* vz_classe_do_fonema(uint32_t codigo) {
    if (codigo >= vozcore::fonemas.size()) return nullptr;
    return vozcore::nomes_das_classes[static_cast<std::size_t>(vozcore::fonemas[codigo].classe)];
}

vz_status vz_pronunciar(const char* palavra, char* saida, uint32_t tamanho) {
    if (palavra == nullptr || saida == nullptr || tamanho == 0) return VZ_ARGUMENTO_INVALIDO;
    saida[0] = '\0';
    return proteger([&] {
        std::string texto;
        for (const auto& posicao : vozcore::fonemas_da_palavra(palavra))
            for (const auto f : posicao.front()) texto += (texto.empty() ? "" : " ") + std::string(vozcore::fonemas[f].simbolo);
        if (texto.empty()) return VZ_SEM_DADOS;
        if (texto.size() >= tamanho) return VZ_ARGUMENTO_INVALIDO;
        std::copy_n(texto.c_str(), texto.size() + 1, saida);
        return VZ_OK;
    });
}

vz_status vz_ler_fonemas(vz_motor* motor, vz_fonema* saida, uint32_t maximo, uint32_t* lidos) {
    if (lidos != nullptr) *lidos = 0;
    if (motor == nullptr || lidos == nullptr || (saida == nullptr && maximo != 0)) return VZ_ARGUMENTO_INVALIDO;
    *lidos = static_cast<uint32_t>(motor->motor.sons.ler_ate({saida, maximo}));
    return *lidos == 0 ? VZ_SEM_DADOS : VZ_OK;
}

vz_status vz_ler_quadros(vz_motor* motor, vz_quadro* saida, uint32_t maximo, uint32_t* lidos) {
    if (lidos != nullptr) *lidos = 0;
    if (motor == nullptr || lidos == nullptr || (saida == nullptr && maximo != 0)) return VZ_ARGUMENTO_INVALIDO;
    *lidos = static_cast<uint32_t>(motor->motor.quadros.ler_ate({saida, maximo}));
    return *lidos == 0 ? VZ_SEM_DADOS : VZ_OK;
}

uint64_t vz_amostras_descartadas(const vz_motor* motor) {
    return motor == nullptr ? 0 : motor->motor.amostras_descartadas.load();
}

uint64_t vz_quadros_descartados(const vz_motor* motor) {
    return motor == nullptr ? 0 : motor->motor.quadros_descartados.load();
}

} // extern "C"
