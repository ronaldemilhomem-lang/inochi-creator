#pragma once

#include "cena.hpp"
#include "vozcore/pngtube.h"

#include <cstdint>
#include <memory>
#include <span>
#include <utility>
#include <vector>

namespace pngtube {

// O andamento de um movimento.
struct Andamento {
    float fase = 0;    // em períodos
    float presenca = 0; // entra e sai aos poucos, de 0 a 1
    bool disparado = false;
    bool falava = false;
};

struct Ativa {
    int expressao = 0;
    std::uint64_t desde = 0;
    std::uint64_t ate = 0;     // 0 fica até ser cancelada
    std::uint64_t saindo = 0;  // quando começou a sair; 0 se está valendo
    std::uint64_t ordem = 0;
    bool segurada = false;     // a pessoa está vendo: fica na frente e não tem duração
    bool pela_condicao = false; // foi a condição dela que chamou
    bool do_botao = false;     // fica até o botão ser apertado de novo
    int na_fila = 0;           // quantas vezes ainda vai tocar depois desta
    std::uint32_t volta = 0;   // muda quando recomeça do primeiro quadro
    float duracao_ms = 0;
    int prioridade = 0;
    std::vector<Andamento> movimentos;
};

// Quais expressões estão valendo e o que as liga e desliga. As medidas da voz são só
// medidas: "volume acima de -10 dB" não quer dizer que a pessoa está com raiva.
class Expressoes {
public:
    // As que estavam valendo continuam no mesmo personagem, como ao editar, mesmo que mudem de posição.
    void trocar_cena(std::shared_ptr<const Cena> cena);
    // A posição que ela tem depois da última troca de cena; -1 se saiu.
    int agora_em(int antes) const noexcept { return antes >= 0 && antes < static_cast<int>(mudanca_.size()) ? mudanca_[static_cast<std::size_t>(antes)] : -1; }

    void palavra(std::uint32_t numero, float confianca, bool sozinha, bool fraca, std::uint64_t agora);
    void quadro(const vp_evento& q, std::uint64_t agora);
    void tecla(std::uint32_t numero, std::uint64_t agora);
    void avancar(std::uint64_t agora, const vp_voz& voz);

    void executar(std::size_t comando, std::uint64_t agora); // sem conferir confiança nem intervalo
    void ativar(int expressao, std::uint64_t agora);
    void segurar(int expressao, std::uint64_t agora); // fora da lista, só solta
    // Um botão por expressão: apertar liga e tira a do outro botão; apertar de novo desliga.
    // O que a voz chamar aparece por um tempo, e depois a do botão volta. Fora da lista, só solta.
    void trocar(int expressao, std::uint64_t agora);
    void cancelar(int expressao, std::uint64_t agora);
    void cancelar_tudo(std::uint64_t agora);

    std::span<Ativa> ativas() noexcept { return ativas_; }
    // Qual expressão manda na camada; -1 se nenhuma. A de maior prioridade vence; no
    // empate, a mais nova. A outra continua por baixo e volta se ainda tiver tempo.
    int dona(int camada) const noexcept;
    int principal() const noexcept;
    std::uint32_t volta(int expressao) const noexcept; // de `dona`: muda a cada recomeço
    bool pediu_piscada() noexcept { return std::exchange(piscar_, false); }
    void piscar() noexcept { piscar_ = true; }

    // O andamento de uma expressão, para quem monta o personagem conferir.
    struct Situacao {
        bool valendo = false, comeca = false, termina = false, do_botao = false;
        int na_fila = 0;
    };
    Situacao situacao(int expressao) const noexcept;

    std::uint64_t execucoes = 0;
    std::uint64_t sem_confianca = 0;
    std::uint64_t cedo_demais = 0;
    std::uint64_t no_meio = 0;
    std::uint64_t sem_condicao = 0; // palavra certa, mas a condição do comando não valia
    int ultimo_comando = -1;

private:
    bool na_frente(const Ativa& a, const Ativa& b) const noexcept;

    struct Vigia {
        std::size_t passo = 0;     // quantas palavras do comando já foram ditas
        std::uint64_t ultima = 0;  // quando foi a última
        std::uint64_t executado = 0;
        bool ja_executou = false;
        float valendo_ms = 0;      // há quanto tempo a condição da voz vale
        bool armado = true;        // precisa deixar de valer antes de disparar de novo
    };

    // O andamento de um nó de Condicao.
    struct Marca {
        std::uint64_t ultimo = 0; // quando aconteceu, ou quando a medida começou a valer
        std::uint64_t proximo = 0; // intervalo e aleatorio
        bool aconteceu = false, agora = false;
        bool valia = false;
    };
    struct Resposta {
        bool vale = false;
        bool pulso = false; // algo aconteceu neste instante, em vez de só continuar valendo
    };
    struct Vigilia { // as condições de uma expressão
        std::vector<Marca> comecar, terminar;
        bool comecou = false, terminou = false; // o que valia no instante anterior
        std::uint64_t ultima = 0;
        bool ja = false;
        bool adiada = false; // a condição já vale, mas o descanso entre duas vezes não acabou
    };

    void tentar(std::size_t i, std::uint64_t agora);
    void chamar(int expressao, std::uint64_t agora, bool pela_condicao, float duracao_ms, int prioridade);
    void recomecar(Ativa& a, std::uint64_t agora);
    Resposta avaliar(const Condicao& c, std::vector<Marca>& marcas, std::size_t& i, std::uint64_t agora, const vp_voz& voz);
    // Leva um acontecimento a todos os nós que esperam por ele.
    template <typename F> void avisar(F interessa, std::uint64_t agora);
    float acaso() noexcept;

    std::shared_ptr<const Cena> cena_;
    std::vector<Ativa> ativas_;
    std::vector<int> mudanca_; // de cada posição da cena anterior para a atual
    std::vector<Vigia> vigias_;
    std::vector<Vigilia> vigilias_;             // uma por expressão
    std::vector<std::vector<Marca>> exigencias_; // a condição de cada comando
    std::vector<char> exigencia_vale_;
    std::vector<int> comecaram_, terminaram_;    // vistas pelas condições no próximo instante
    bool piscar_ = false;
    std::uint64_t semente_ = 0xD1B54A32D192ED03ULL;
    std::uint64_t ordem_ = 0;
};

} // namespace pngtube
