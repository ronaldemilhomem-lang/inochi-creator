#include "vozcore/pngtube.h"

#include "modulo.hpp"

#include <new>
#include <system_error>

struct vp_modulo {
    pngtube::Modulo modulo;
};

namespace {
template <typename F>
vp_status proteger(F f) noexcept {
    try {
        return f();
    } catch (const std::bad_alloc&) {
        return VP_SEM_MEMORIA;
    } catch (...) {
        return VP_ERRO_DO_SISTEMA;
    }
}
} // namespace

extern "C" {

uint32_t vp_versao_abi(void) { return VP_VERSAO_ABI; }
const char* vp_versao(void) { return PNGTUBE_VERSAO; }

vp_status vp_criar(uint32_t por_segundo, vp_modulo** saida) {
    if (saida == nullptr) return VP_ARGUMENTO_INVALIDO;
    *saida = nullptr;
    if (por_segundo > 240) return VP_ARGUMENTO_INVALIDO;
    return proteger([&] {
        *saida = new vp_modulo{pngtube::Modulo(por_segundo)};
        return VP_OK;
    });
}

void vp_destruir(vp_modulo* modulo) { delete modulo; }

vp_status vp_publicar(vp_modulo* modulo, const vp_evento* eventos, uint32_t quantidade) {
    if (modulo == nullptr || (eventos == nullptr && quantidade != 0)) return VP_ARGUMENTO_INVALIDO;
    return modulo->modulo.publicar({eventos, quantidade}) ? VP_OK : VP_FILA_CHEIA;
}

vp_status vp_avancar(vp_modulo* modulo, uint32_t ms) {
    if (modulo == nullptr) return VP_ARGUMENTO_INVALIDO;
    return proteger([&] { return modulo->modulo.avancar(ms) ? VP_OK : VP_ARGUMENTO_INVALIDO; });
}

vp_status vp_ler_voz(vp_modulo* modulo, vp_voz* saida) {
    if (modulo == nullptr || saida == nullptr) return VP_ARGUMENTO_INVALIDO;
    return proteger([&] {
        *saida = modulo->modulo.voz();
        return VP_OK;
    });
}

} // extern "C"
