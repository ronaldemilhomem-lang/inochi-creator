#pragma once

#include "boca.hpp"
#include "cena.hpp"
#include "expressoes.hpp"
#include "vozcore/pngtube.h"

#include <cstdint>
#include <functional>
#include <memory>
#include <vector>

namespace pngtube {

struct Parte {
    int imagem = -1;
    Matriz lugar;     // dos pixels da imagem para a tela do personagem
    float forca = 0;  // de 0 a 1
    bool operator==(const Parte&) const = default;
};

// Uma imagem, ou a mistura de duas durante uma transição.
struct Item {
    Parte a, b;
    float opacidade = 1;
    int mascara_de = 0, mascara_ate = 0; // trecho de Quadro::mascaras
    bool operator==(const Item&) const = default;
};

// O que aparece em um instante, de trás para a frente.
struct Quadro {
    std::vector<Item> itens;
    std::vector<Parte> mascaras;
    std::array<float, 3> cor{};
    float cor_forca = 0;
    bool operator==(const Quadro&) const = default;
};

// Decide o que aparece a cada instante. Não desenha e não olha o relógio: com os mesmos
// eventos e os mesmos tempos, a resposta é sempre a mesma.
class Animador {
public:
    void trocar_cena(std::shared_ptr<const Cena> cena);
    const std::shared_ptr<const Cena>& cena() const noexcept { return cena_; }

    void receber(const vp_evento& e, std::uint64_t agora);
    void avancar(const vp_voz& voz, std::uint64_t agora);
    void pausar(bool pausado) noexcept { pausado_ = pausado; } // a voz continua sendo ouvida

    // Diz se a imagem já está na memória. A que não está espera, e a anterior continua.
    void perguntar(std::function<bool(int imagem)> pronta) { pronta_ = std::move(pronta); }
    // As imagens que vão aparecer logo, da mais urgente para a menos.
    void proximas(std::vector<int>& imagens, int quantas) const;

    const Quadro& quadro() const noexcept { return quadro_; }
    Expressoes& expressoes() noexcept { return expressoes_; }
    const Boca& boca() const noexcept { return boca_; }

private:
    struct Gesticulado { // quanto os movimentos tiram a camada do lugar
        float dx = 0, dy = 0, sx = 1, sy = 1, rot = 0;
    };
    struct Vida { // o andamento de cada camada
        int sequencia = -2;
        double no_quadro_ms = 0; // há quanto tempo a imagem de agora está na tela
        std::int64_t passo = 0;  // quantas imagens já passaram desde o começo
        int sorteada = -1;
        bool saindo = false;     // tocando as últimas imagens antes de dar lugar à próxima
        std::uint32_t volta = 0; // a de Ativa, para recomeçar junto
        int imagem = -1;
        int de = -1;            // a imagem que está saindo
        float cruzando_ms = 0, cruzar_ms = 0;
        Curva curva = Curva::suave;
        float ate_piscar_ms = 0;
        float piscando_ms = 0;
        int piscadas = 0;        // quantas faltam depois desta
        bool pisca_de_novo = false;
        bool deu_a_vez = false;  // a piscada parou no meio porque a pessoa falou
        int dona = -1;
        Efeito efeito = Efeito::nenhum;
        float efeito_ms = 0, efeito_dura_ms = 0;
        std::vector<Andamento> movimentos;
        Gesticulado proprio, total, vinculo;
        Matriz mundo;
        float opacidade = 1;
        bool visivel = true;
    };

    int escolher(std::size_t i, const vp_voz& voz);
    bool some(std::size_t i, bool fala) const;
    bool ha_fala(const vp_voz& voz) const;
    void olhar_as_piscadas(const vp_voz& voz, float dt);
    int piscada_de(const Camada& c, bool falando, bool fala) const;
    void comecar_a_piscar(std::size_t i, int piscada);
    float duracao_da_piscada(const Camada& c, int piscada) const;
    struct Modo_de_tocar {
        float transicao_ms = 0;
        Curva curva = Curva::suave;
        float velocidade = 1;
        bool recomecar = false;
        bool boca = false; // uma boca não pode esperar pelas imagens de entrada e saída
    };
    void tocar(Vida& v, int sequencia, float dt, const Modo_de_tocar& modo);
    int qual_imagem(const Sequencia& s, Vida& v);
    void mover(const Movimento& m, Andamento& a, const vp_voz& voz, float dt, bool saindo, std::uint32_t semente, Gesticulado& g) const;
    float acaso(); // de 0 a 1

    std::shared_ptr<const Cena> cena_;
    std::function<bool(int)> pronta_;
    std::vector<Vida> vidas_;
    Expressoes expressoes_;
    Boca boca_;
    Quadro quadro_;
    std::uint64_t antes_ = 0;
    std::uint64_t semente_ = 0x9E3779B97F4A7C15ULL;
    float nivel_ = 0; // volume de 0 a 1, amaciado
    bool pausado_ = false;
};

} // namespace pngtube
