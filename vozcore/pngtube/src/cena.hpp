#pragma once

#include "matriz.hpp"

#include <array>
#include <cstdint>
#include <memory>
#include <string>
#include <string_view>
#include <vector>

namespace pngtube {

// O personagem pronto para animar. Vem em JSON, montado e conferido pelo editor; as
// ligações são posições nas listas, e -1 quer dizer "nenhuma". Só leitura.

// Formas da boca. Um personagem não precisa ter todas.
enum Visema { fechada, som_a, som_e, som_i, som_o, som_u, nasal, labial, labiodental, dental, palatal, velar, desconhecido, visemas };

enum class Curva { linear, suave, acelera, desacelera, elastica, quica };
float aplicar(Curva curva, float t) noexcept; // de 0 a 1; a elástica passa um pouco de 1

struct Imagem {
    std::string arquivo;     // caminho em UTF-8
    int largura = 0, altura = 0;
    Matriz lugar;            // dos pixels da imagem para a tela do personagem
    bool tirar_cor = false;  // troca uma cor de fundo por transparência
    std::array<std::uint8_t, 3> cor{};
    float tolerancia = 0;    // de 0 a 1
    bool operator==(const Imagem&) const = default;
};

enum class Modo { continua, unica, alternada, aleatoria };

struct Sequencia {
    std::vector<int> imagens; // pode ser vazia: nada aparece
    float por_segundo = 8;
    Modo modo = Modo::continua;
    float voz_na_velocidade = 0; // de 0 a 1
    float transicao_ms = 0;      // ao entrar nesta sequência
    Curva curva = Curva::suave;
};

enum class Gesto { respiracao, balanco, flutuacao, salto, tremor, impacto, volume };
enum class Quando { sempre, falando, calado, ao_falar };

struct Movimento {
    Gesto gesto = Gesto::respiracao;
    Quando quando = Quando::sempre;
    float amplitude = 0;  // pixels, graus ou porcentagem, conforme o gesto
    float periodo_ms = 1000;
    float voz_na_amplitude = 0; // de 0 a 1
    float voz_na_velocidade = 0;
    Curva curva = Curva::suave;
};

struct Camada {
    int pai = -1; // pode estar antes ou depois na lista, que é a ordem do desenho
    bool visivel = true;
    float opacidade = 1;
    float x = 0, y = 0, escala = 1, rotacao = 0;
    Ponto origem; // em volta de onde gira e aumenta
    int mascara = -1;  // só aparece onde esta outra camada aparece
    int vinculo = -1;  // acompanha o movimento de outra camada
    float vinculo_forca = 1;
    float vinculo_atraso_ms = 0;

    int silencio = -1, fala = -1;
    int piscada = -1, piscada_falando = -1;
    float piscada_de_ms = 2500, piscada_ate_ms = 6000;
    std::array<int, visemas> boca;
    bool tem_boca = false;
    std::vector<Movimento> movimentos;

    Camada() { boca.fill(-1); }
};

struct Troca {
    int camada = -1;
    int silencio = -1, fala = -1; // -1 esconde a camada
    bool manter_boca = false;
};

struct MovimentoDaCamada {
    int camada = -1;
    Movimento movimento;
};

enum class Efeito { nenhum, dissolver, crescer, deslizar, pular };

struct Expressao {
    int prioridade = 0;
    float duracao_ms = 3000; // 0 fica até ser cancelada
    float entrada_ms = 150, saida_ms = 150;
    Efeito entrada = Efeito::nenhum, saida = Efeito::nenhum;
    std::vector<Troca> trocas;
    std::vector<MovimentoDaCamada> movimentos;
    std::array<float, 3> cor{};
    float cor_forca = 0;
};

enum class Gatilho { palavra, volume, frequencia, entonacao };
enum class Acao { ativar, alternar, cancelar };

struct Comando {
    Gatilho gatilho = Gatilho::palavra;
    std::vector<std::uint32_t> palavras; // ditas nesta ordem
    float janela_ms = 2500;              // entre uma palavra e a próxima
    float confianca = 0.7F;
    bool sozinha = false; // só vale dita entre dois silêncios
    float limite = 0;    // dBFS, hertz ou o valor de vp_entonacao
    bool acima = true;
    float durante_ms = 200;
    float intervalo_ms = 1500;
    Acao acao = Acao::ativar;
    std::vector<int> expressoes;
};

struct SomParaVisema {
    std::string som;
    int visema = desconhecido;
};

struct OpcoesDaBoca {
    bool fonemas = true;       // falso usa só a atividade e o volume
    float confianca = 0.25F;   // abaixo dela o som é tratado como desconhecido
    float volume_minimo = -80; // mais baixo que isto, a boca fecha
    float estabilidade_ms = 20;
    float duracao_minima_ms = 40;
    float transicao_ms = 40;
    std::vector<SomParaVisema> sons;
};

struct Cena {
    int largura = 1000, altura = 1000;
    std::vector<Imagem> imagens;
    std::vector<Sequencia> sequencias;
    std::vector<Camada> camadas; // de trás para a frente
    std::vector<int> ordem;      // as camadas de novo, cada pai antes dos filhos
    std::vector<Expressao> expressoes;
    std::vector<Comando> comandos;
    OpcoesDaBoca boca;

    // Nulo se o texto não é uma cena ou se alguma ligação aponta para fora das listas.
    static std::shared_ptr<const Cena> ler(std::string_view json);
};

} // namespace pngtube
