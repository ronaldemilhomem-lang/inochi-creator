#include "modulo.hpp"

#include <algorithm>
#include <array>

namespace pngtube {

Modulo::Modulo(std::uint32_t por_segundo) : por_segundo_(por_segundo), copia_(voz_.estado()) {
    if (por_segundo_ != 0) thread_ = std::thread([this] { rodar(); });
}

Modulo::~Modulo() {
    parar_ = true;
    if (thread_.joinable()) thread_.join();
}

bool Modulo::publicar(std::span<const vp_evento> eventos) noexcept {
    const auto agora = Relogio::now();
    std::uint64_t perdidos = 0;
    for (const auto& e : eventos) {
        const Recebido r{e, agora};
        if (fila_.escrever({&r, 1}) == 0) ++perdidos;
    }
    if (perdidos != 0) descartados_.fetch_add(perdidos, std::memory_order_relaxed);
    return perdidos == 0;
}

bool Modulo::avancar(std::uint32_t ms) {
    if (por_segundo_ != 0) return false;
    manual_ms_ += ms;
    passo(manual_ms_);
    return true;
}

vp_voz Modulo::voz() const {
    const std::lock_guard guarda(trava_);
    return copia_;
}

void Modulo::rodar() {
    Ritmo ritmo;
    const auto comeco = Relogio::now();
    const std::chrono::nanoseconds periodo(1'000'000'000 / por_segundo_);
    while (!parar_.load(std::memory_order_relaxed)) {
        ritmo.esperar(periodo);
        passo(static_cast<std::uint64_t>(std::chrono::duration_cast<std::chrono::milliseconds>(Relogio::now() - comeco).count()));
    }
}

void Modulo::passo(std::uint64_t agora_ms) {
    std::array<Recebido, 64> lote;
    const auto agora = Relogio::now();
    while (const auto n = fila_.ler_ate(lote)) {
        for (const auto& r : std::span(lote).first(n)) {
            const float ms = std::chrono::duration<float, std::milli>(agora - r.quando).count();
            espera_ += (ms - espera_) / 64;
            maior_espera_ = std::max(maior_espera_, ms);
            voz_.receber(r.evento, agora_ms);
        }
    }
    voz_.avancar(agora_ms);
    auto& v = voz_.estado();
    v.descartados = descartados_.load(std::memory_order_relaxed);
    v.espera_ms = espera_;
    v.maior_espera_ms = maior_espera_;
    const std::lock_guard guarda(trava_);
    copia_ = v;
}

} // namespace pngtube
