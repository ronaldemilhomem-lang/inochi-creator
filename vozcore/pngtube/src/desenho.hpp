#pragma once

#include "acervo.hpp"
#include "animacao.hpp"

#include <cstdint>
#include <memory>
#include <string>

namespace pngtube {

// Desenha um instante em uma tela transparente, com a cor multiplicada pelo alfa.
class Desenhista {
public:
    virtual ~Desenhista() = default;
    Desenhista() = default;
    Desenhista(const Desenhista&) = delete;
    Desenhista& operator=(const Desenhista&) = delete;

    // Falso quando a placa de vídeo falhou e este desenhista não serve mais.
    virtual bool desenhar(const Quadro& quadro, const Figuras& figuras, const Matriz& tela, int largura, int altura) = 0;
    // Copia o que foi desenhado para a memória, no tamanho pedido. A placa pode entregar
    // a imagem na chamada seguinte, em vez de fazer o processador esperar; `pronta` diz
    // se há uma imagem em `saida`.
    virtual bool copiar(int largura, int altura, bool esperar, Pontos& saida, bool& pronta) = 0;
    virtual bool usa_gpu() const noexcept = 0;
    virtual const std::string& nome() const noexcept = 0;
    virtual std::size_t bytes() const noexcept = 0; // imagens e telas que mantém
};

std::unique_ptr<Desenhista> criar_desenhista_cpu();
// Nulo quando não há placa. `aceitar_imitada` usa a que o Windows imita no processador,
// que só serve para testes.
std::unique_ptr<Desenhista> criar_desenhista_gpu(bool aceitar_imitada);

// Reduz ou aumenta mantendo a transparência; usado na prévia.
void redimensionar(const Pontos& de, int largura, int altura, Pontos& para);

} // namespace pngtube
