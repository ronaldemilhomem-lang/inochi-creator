#pragma once

#include "cena.hpp"
#include "vozcore/pngtube.h"

#include <cstdint>

namespace pngtube {

// Escolhe a forma da boca. Só usa o que o motor de voz já reconheceu; quando ele não
// tem certeza, mostra a boca aberta comum em vez de chutar uma vogal. Sem o
// reconhecimento de sons, segue a atividade vocal e o volume.
class Boca {
public:
    void configurar(const OpcoesDaBoca& opcoes);
    void receber(const vp_evento& quadro) noexcept; // 10 ms de voz
    void parar() noexcept { *this = Boca(std::move(opcoes_)); }

    int visema() const noexcept { return atual_; }
    std::uint64_t trocas() const noexcept { return trocas_; }
    const OpcoesDaBoca& opcoes() const noexcept { return opcoes_; }

    Boca() = default;

private:
    explicit Boca(OpcoesDaBoca&& o) : opcoes_(std::move(o)) {}
    int alvo(const vp_evento& q) const noexcept;

    OpcoesDaBoca opcoes_;
    int atual_ = fechada;
    int candidato_ = fechada;
    float candidato_ms_ = 0; // há quanto tempo o candidato é o mesmo
    float atual_ms_ = 1e6F;
    float pico_ = -120; // o volume mais alto de há pouco, em dBFS
    float sem_som_ms_ = 0; // há quanto tempo há voz e o motor não diz som nenhum
    std::uint64_t trocas_ = 0;
};

} // namespace pngtube
