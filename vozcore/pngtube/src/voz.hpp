#pragma once

#include "vozcore/pngtube.h"

#include <cstdint>

namespace pngtube {

// Junta os eventos do motor no estado atual da voz. O relógio vem de fora, em
// milissegundos, para que os testes repitam sempre o mesmo resultado.
class Voz {
public:
    static constexpr std::uint64_t parada_ms = 500; // sem quadros, o microfone parou

    void receber(const vp_evento& e, std::uint64_t agora) noexcept;
    void avancar(std::uint64_t agora) noexcept;
    const vp_voz& estado() const noexcept { return v_; }
    vp_voz& estado() noexcept { return v_; }

private:
    void calar(std::uint64_t agora) noexcept;

    vp_voz v_ = inicial();
    std::uint64_t ultimo_quadro_ = 0;
    std::uint64_t mudou_ = 0; // quando começou a falar ou se calou

    static vp_voz inicial() noexcept {
        vp_voz v{};
        v.volume_dbfs = -120;
        return v;
    }
};

} // namespace pngtube
