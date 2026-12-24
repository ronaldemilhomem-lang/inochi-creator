#pragma once

#include <chrono>

namespace pngtube {

using Relogio = std::chrono::steady_clock;

// Marca o passo dos quadros. O relógio comum do Windows só acorda a cada 15,6 ms,
// o que não serve para 60 quadros por segundo.
class Ritmo {
public:
    Ritmo();
    ~Ritmo();
    Ritmo(const Ritmo&) = delete;
    Ritmo& operator=(const Ritmo&) = delete;

    // Espera o próximo quadro. Um atraso grande não é compensado com uma rajada: os
    // quadros que não couberam são pulados, e a resposta diz quantos foram.
    unsigned esperar(std::chrono::nanoseconds periodo);

private:
    Relogio::time_point proximo_ = Relogio::now();
    void* temporizador_ = nullptr;
};

} // namespace pngtube
