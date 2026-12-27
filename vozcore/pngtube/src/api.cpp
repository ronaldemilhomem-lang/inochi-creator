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

vp_status carregar(vp_modulo* modulo, const char* json, uint32_t bytes, const vp_desenho* desenho, vp_carga* carga) {
    if (modulo == nullptr || (json != nullptr && bytes == 0)) return VP_ARGUMENTO_INVALIDO;
    return proteger([&] {
        vp_carga c{};
        const auto s = modulo->modulo.carregar(json != nullptr ? std::string_view(json, bytes) : std::string_view(), c, desenho);
        if (carga != nullptr) *carga = c;
        return s;
    });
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

vp_status vp_examinar_imagem(const char* caminho, vp_imagem* saida) {
    if (caminho == nullptr || saida == nullptr) return VP_ARGUMENTO_INVALIDO;
    *saida = {};
    return proteger([&] {
        pngtube::Exame e;
        const auto f = pngtube::examinar(caminho, e);
        if (f != pngtube::Falha::nenhuma) return pngtube::para_status(f);
        const auto n = [](int v) { return static_cast<uint32_t>(v); };
        *saida = {n(e.largura), n(e.altura), e.tem_transparencia ? 1U : 0U, e.vazia ? 1U : 0U, n(e.x), n(e.y), n(e.w), n(e.h)};
        return VP_OK;
    });
}

vp_status vp_carregar(vp_modulo* modulo, const char* json, uint32_t bytes, vp_carga* carga) { return carregar(modulo, json, bytes, nullptr, carga); }

vp_status vp_carregar_com_desenho(vp_modulo* modulo, const char* json, uint32_t bytes, const vp_desenho* desenho, vp_carga* carga) {
    return desenho == nullptr ? VP_ARGUMENTO_INVALIDO : carregar(modulo, json, bytes, desenho, carga);
}

vp_status vp_definir_desenho(vp_modulo* modulo, const vp_desenho* desenho) {
    if (modulo == nullptr || desenho == nullptr) return VP_ARGUMENTO_INVALIDO;
    return proteger([&] { return modulo->modulo.definir_desenho(*desenho); });
}

#define FAZER(chamada)                                  \
    if (modulo == nullptr) return VP_ARGUMENTO_INVALIDO; \
    return proteger([&] {                                \
        modulo->modulo.chamada;                          \
        return VP_OK;                                    \
    })

vp_status vp_pausar(vp_modulo* modulo, uint32_t pausar) { FAZER(pausar(pausar != 0)); }
vp_status vp_executar_comando(vp_modulo* modulo, uint32_t comando) { FAZER(executar(comando)); }
vp_status vp_ativar_expressao(vp_modulo* modulo, uint32_t expressao) { FAZER(ativar(expressao)); }
vp_status vp_cancelar_expressao(vp_modulo* modulo, int32_t expressao) { FAZER(cancelar(expressao)); }
vp_status vp_segurar_expressao(vp_modulo* modulo, int32_t expressao) { FAZER(segurar(expressao)); }
vp_status vp_trocar_expressao(vp_modulo* modulo, int32_t expressao) { FAZER(trocar(expressao)); }

vp_status vp_apertar_tecla(vp_modulo* modulo, uint32_t tecla) { FAZER(apertar(tecla)); }
vp_status vp_piscar(vp_modulo* modulo) { FAZER(piscar()); }

vp_status vp_ler_expressoes(vp_modulo* modulo, uint32_t* marcas, uint32_t* quantidade) {
    if (modulo == nullptr || quantidade == nullptr || (marcas == nullptr && *quantidade != 0)) return VP_ARGUMENTO_INVALIDO;
    return proteger([&] {
        *quantidade = modulo->modulo.ler_expressoes({marcas, *quantidade});
        return VP_OK;
    });
}

vp_status vp_pedir_previa(vp_modulo* modulo, uint32_t largura, uint32_t altura) {
    if (largura > 4096 || altura > 4096) return VP_ARGUMENTO_INVALIDO;
    FAZER(pedir_previa(largura, altura));
}

vp_status vp_ler_previa(vp_modulo* modulo, uint8_t* pontos, uint32_t bytes, uint32_t* largura, uint32_t* altura, uint64_t* numero) {
    if (modulo == nullptr || (pontos == nullptr && bytes != 0) || largura == nullptr || altura == nullptr || numero == nullptr) return VP_ARGUMENTO_INVALIDO;
    return proteger([&] { return modulo->modulo.ler_previa({pontos, bytes}, *largura, *altura, *numero); });
}

vp_status vp_ler_estado(vp_modulo* modulo, vp_estado* saida) {
    if (modulo == nullptr || saida == nullptr) return VP_ARGUMENTO_INVALIDO;
    return proteger([&] {
        *saida = modulo->modulo.estado();
        return VP_OK;
    });
}

vp_status vp_definir_saida(vp_modulo* modulo, const char* nome) {
    std::string n;
    for (const char* p = nome; p != nullptr && *p != '\0'; ++p) {
        const char c = *p;
        if (n.size() == 60 || !((c >= 'a' && c <= 'z') || (c >= 'A' && c <= 'Z') || (c >= '0' && c <= '9') || c == '-')) return VP_ARGUMENTO_INVALIDO;
        n += c;
    }
    if (nome != nullptr && n.empty()) return VP_ARGUMENTO_INVALIDO;
    FAZER(definir_saida(n));
}

vp_status vp_ler_saida(vp_modulo* modulo, vp_saida* saida) {
    if (modulo == nullptr || saida == nullptr) return VP_ARGUMENTO_INVALIDO;
    return proteger([&] {
        *saida = modulo->modulo.saida();
        return VP_OK;
    });
}

} // extern "C"
