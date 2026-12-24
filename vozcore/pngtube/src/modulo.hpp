#pragma once

#include "fila.hpp" // a mesma fila sem travas do motor
#include "ritmo.hpp"
#include "voz.hpp"

#include <atomic>
#include <cstdint>
#include <mutex>
#include <span>
#include <thread>

namespace pngtube {

// Uma thread entrega os eventos, outra os usa. A única ligação entre elas é a
// fila, então o desenho nunca atrasa a análise da voz.
class Modulo {
public:
    explicit Modulo(std::uint32_t por_segundo);
    ~Modulo();
    Modulo(const Modulo&) = delete;
    Modulo& operator=(const Modulo&) = delete;

    bool publicar(std::span<const vp_evento> eventos) noexcept;
    bool avancar(std::uint32_t ms); // falso quando o módulo anda sozinho
    vp_voz voz() const;

private:
    struct Recebido {
        vp_evento evento;
        Relogio::time_point quando;
    };

    void rodar();
    void passo(std::uint64_t agora_ms);

    vozcore::Fila<Recebido> fila_{1024}; // cerca de 8 s de voz
    std::atomic<std::uint64_t> descartados_{0};
    const std::uint32_t por_segundo_;
    std::uint64_t manual_ms_ = 0;

    Voz voz_; // só da thread que avança
    float espera_ = 0, maior_espera_ = 0;
    mutable std::mutex trava_; // protege só a cópia que é lida de fora
    vp_voz copia_;

    std::atomic<bool> parar_{false};
    std::thread thread_;
};

} // namespace pngtube
