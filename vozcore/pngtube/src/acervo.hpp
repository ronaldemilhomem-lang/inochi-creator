#pragma once

#include "imagem.hpp"

#include <list>
#include <memory>
#include <mutex>
#include <vector>

namespace pngtube {

using Figuras = std::vector<std::shared_ptr<Figura>>; // na ordem de Cena::imagens; nula se não é usada

struct Carga {
    std::uint32_t usadas = 0; // imagens que alguma sequência em uso mostra
    std::uint32_t lidas = 0;  // as que não estavam guardadas
    std::vector<std::pair<int, Falha>> falhas;
    std::size_t bytes = 0;
};

// Guarda as imagens já preparadas, para que mudar uma configuração ou desfazer não
// leia os arquivos de novo.
class Acervo {
public:
    explicit Acervo(std::size_t limite = 256U << 20U) : limite_(limite) {}

    // `escala` leva da tela do personagem para a imagem final.
    Figuras carregar(const Cena& cena, float escala, Carga& carga);
    void definir_limite(std::size_t bytes);

private:
    void podar();

    std::mutex trava_;
    std::list<std::shared_ptr<Figura>> guardadas_; // a usada por último na frente
    std::size_t limite_;
};

} // namespace pngtube
