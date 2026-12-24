#pragma once

#include "cena.hpp"

#include <cstddef>
#include <cstdint>
#include <memory>
#include <span>
#include <string>
#include <vector>

namespace pngtube {

constexpr int maior_lado = 8192;
constexpr std::int64_t maximo_de_pontos = 40'000'000; // 160 MB abertos
constexpr std::size_t maior_arquivo = 64U << 20U;

enum class Falha { nenhuma, nao_abre, nao_e_png, grande_demais, danificada, sem_memoria };

// Pontos BGRA de 8 bits, do canto de cima, à esquerda.
struct Pontos {
    int largura = 0, altura = 0;
    std::vector<std::uint32_t> p;

    std::uint32_t* linha(int y) noexcept { return p.data() + static_cast<std::ptrdiff_t>(y) * largura; }
    const std::uint32_t* linha(int y) const noexcept { return p.data() + static_cast<std::ptrdiff_t>(y) * largura; }
};

struct Exame {
    int largura = 0, altura = 0;
    bool tem_transparencia = false; // algum ponto não é opaco
    bool vazia = false;             // nada para ver
    int x = 0, y = 0, w = 0, h = 0; // a parte que aparece
};

// Confere o arquivo inteiro antes de abrir: assinatura, tamanhos, soma de cada bloco e o
// fim. Um PNG cortado pela metade não passa.
Falha conferir_png(std::span<const std::uint8_t> dados, int& largura, int& altura);
Falha ler_arquivo(const std::string& caminho, std::vector<std::uint8_t>& dados);
// Só para dados já conferidos. O alfa não vem multiplicado na cor.
bool decodificar(std::span<const std::uint8_t> dados, int largura, int altura, Pontos& saida);

Falha examinar(const std::string& caminho, Exame& saida);

// Uma imagem pronta para desenhar: só a parte que aparece, reduzida até perto do tamanho
// em que será vista, com a cor multiplicada pelo alfa e uma borda transparente de 1 ponto.
struct Figura {
    std::string chave;
    Imagem origem; // para ler de novo se os pontos já foram soltos
    int reducao = 1;
    int largura = 0, altura = 0; // com a borda
    Matriz ajuste;               // dos pontos daqui para os pixels da imagem original
    Pontos pontos;               // vazio quando já está na placa de vídeo
    std::vector<std::pair<int, int>> trechos; // por linha, de onde até onde há o que ver
    std::size_t bytes() const noexcept { return static_cast<std::size_t>(largura) * static_cast<std::size_t>(altura) * 4; }
};

// Lê a imagem em `origem`, com os lados divididos por `reducao` (1, 2, 4, 8...).
Falha preparar(Figura& figura);

} // namespace pngtube
