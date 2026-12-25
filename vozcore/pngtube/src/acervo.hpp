#pragma once

#include "imagem.hpp"

#include <condition_variable>
#include <list>
#include <memory>
#include <mutex>
#include <string>
#include <thread>
#include <unordered_map>
#include <vector>

namespace pngtube {

using Figuras = std::vector<std::shared_ptr<Figura>>; // na ordem de Cena::imagens; nula se não é usada

constexpr std::size_t comeco_da_sequencia = 8; // imagens sempre prontas para começar na hora

struct Carga {
    std::uint32_t usadas = 0; // imagens que alguma sequência em uso mostra
    std::uint32_t lidas = 0;  // as que não estavam guardadas
    std::vector<std::pair<int, Falha>> falhas;
    std::size_t bytes = 0;
    // As que não couberam no limite. Só são lidas quando estão para aparecer.
    std::vector<std::shared_ptr<Figura>> adiadas;
};

// Guarda as imagens já preparadas, para que mudar uma configuração ou desfazer não
// leia os arquivos de novo.
class Acervo {
public:
    explicit Acervo(std::size_t limite = 256U << 20U) : limite_(limite) {}

    // `escala` leva da tela do personagem para a imagem final.
    // O começo de cada sequência é sempre lido; o resto, até o limite de memória.
    Figuras carregar(const Cena& cena, float escala, Carga& carga);
    void definir_limite(std::size_t bytes);

private:
    void podar();

    std::mutex trava_;
    std::list<std::shared_ptr<Figura>> guardadas_; // a usada por último na frente
    std::unordered_map<std::string, std::list<std::shared_ptr<Figura>>::iterator> por_chave_;
    std::size_t limite_;
};

// Lê imagens em outra thread, uma por vez, na ordem dos pedidos. A thread só nasce no
// primeiro pedido: a maioria dos personagens cabe inteira na memória.
class Carregador {
public:
    Carregador() = default;
    ~Carregador();
    Carregador(const Carregador&) = delete;
    Carregador& operator=(const Carregador&) = delete;
    void pedir(std::shared_ptr<Figura> figura); // já pega
private:
    void rodar();
    std::mutex trava_;
    std::condition_variable chegou_;
    std::list<std::shared_ptr<Figura>> fila_;
    bool parar_ = false;
    std::thread thread_;
};

} // namespace pngtube
