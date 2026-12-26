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
    std::vector<float> duracoes; // de cada imagem, em ms; vazia usa por_segundo
    int vezes = 0;               // 0 repete sem parar; depois da última, fica na imagem final
    bool inverso = false;        // só o miolo toca de trás para a frente
    // As primeiras tocam uma vez ao entrar e as últimas uma vez ao sair; o miolo se repete.
    int entrada = 0, saida = 0;

    int miolo() const noexcept { return static_cast<int>(imagens.size()) - entrada - saida; }
    float duracao(std::size_t i) const noexcept { return i < duracoes.size() ? duracoes[i] : 1000 / por_segundo; }
};

// Quando uma animação começa ou termina. Uma árvore: `todas` e `qualquer` juntam as filhas.
struct Condicao {
    enum Tipo { todas, qualquer, silencio, fala, vogal, volume, palavra, intervalo, aleatorio, tecla, manual, comecou, terminou, valendo };
    Tipo tipo = todas;
    bool negar = false;
    // silencio e fala: há quanto tempo, em ms. volume: dBFS e por quanto tempo.
    // intervalo e aleatorio: de quanto em quanto, em ms. palavra: confiança.
    float a = 0, b = 0;
    int numero = -1;       // a palavra, a tecla, a vogal (som_a a som_u) ou a expressão
    bool opcao = false;    // volume: acima do limite; palavra: só dita sozinha
    float memoria_ms = 1000; // por quanto tempo um acontecimento conta junto com as outras
    std::vector<Condicao> filhas;

    bool existe() const noexcept { return tipo > qualquer || !filhas.empty(); }
    // Para guardar o andamento de cada nó em uma lista, na ordem da leitura.
    std::size_t nos() const noexcept {
        std::size_t n = 1;
        for (const auto& f : filhas) n += f.nos();
        return n;
    }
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
    bool piscada_sozinha = true;             // falso só pisca quando pedem
    int piscada_vezes = 1;                   // seguidas, a cada piscada
    float piscada_ms = 0;                    // quanto dura uma; 0 usa o tempo das imagens
    Quando piscada_quando = Quando::sempre;
    // A camada da fala: enquanto a piscada aparece, ela some, e volta quando a pessoa fala.
    int reveza = -1;
    int reveza_corpo = -1; // a do corpo separado, quando a piscada traz o personagem inteiro
    bool cobre_a_fala = false; // a imagem de olhos abertos também tapa a boca, e some enquanto a pessoa fala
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

// O que fazer se a expressão já está valendo e é chamada de novo.
enum class SeJa { renovar, ignorar, reiniciar, enfileirar };

enum class Efeito { nenhum, dissolver, crescer, deslizar, pular };

struct Expressao {
    std::string id; // para reconhecer a mesma depois de uma mudança; vazio usa a posição
    int prioridade = 0;
    float duracao_ms = 3000; // 0 fica até ser cancelada
    float entrada_ms = 150, saida_ms = 150;
    Efeito entrada = Efeito::nenhum, saida = Efeito::nenhum;
    std::vector<Troca> trocas;
    std::vector<MovimentoDaCamada> movimentos;
    std::array<float, 3> cor{};
    float cor_forca = 0;
    SeJa se_ja = SeJa::renovar;
    Condicao comecar, terminar;   // sem filhas, não fazem nada
    bool enquanto_valer = false;  // termina quando `comecar` deixa de valer
    float intervalo_ms = 0;       // o menor tempo entre dois começos pelas condições
};

enum class Gatilho { palavra, volume, frequencia, entonacao };
enum class Acao { ativar, alternar, cancelar, piscar };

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
    Condicao condicao;       // precisa valer também; sem filhas, sempre vale
    float duracao_ms = -1;   // no lugar da duração das expressões; negativa usa a delas
    bool tem_prioridade = false;
    int prioridade = 0;      // no lugar da prioridade das expressões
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
    std::string id; // de qual personagem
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
