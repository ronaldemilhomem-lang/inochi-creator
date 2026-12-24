#pragma once

#include "cena.hpp"
#include "vozcore/pngtube.h"

#include <cstdint>
#include <memory>
#include <span>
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
    std::vector<Andamento> movimentos;
};

// Quais expressões estão valendo e o que as liga e desliga. As medidas da voz são só
// medidas: "volume acima de -10 dB" não quer dizer que a pessoa está com raiva.
class Expressoes {
public:
    // As que estavam valendo continuam se as listas têm o mesmo tamanho, como ao editar.
    void trocar_cena(std::shared_ptr<const Cena> cena);

    void palavra(std::uint32_t numero, float confianca, bool sozinha, std::uint64_t agora);
    void quadro(const vp_evento& q, std::uint64_t agora);
    void avancar(std::uint64_t agora);

    void executar(std::size_t comando, std::uint64_t agora); // sem conferir confiança nem intervalo
    void ativar(int expressao, std::uint64_t agora);
    void segurar(int expressao, std::uint64_t agora); // fora da lista, só solta
    void cancelar(int expressao, std::uint64_t agora);
    void cancelar_tudo(std::uint64_t agora);

    std::span<Ativa> ativas() noexcept { return ativas_; }
    // Qual expressão manda na camada; -1 se nenhuma. A de maior prioridade vence; no
    // empate, a mais nova. A outra continua por baixo e volta se ainda tiver tempo.
    int dona(int camada) const noexcept;
    int principal() const noexcept;

    std::uint64_t execucoes = 0;
    std::uint64_t sem_confianca = 0;
    std::uint64_t cedo_demais = 0;
    std::uint64_t no_meio = 0;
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

    void tentar(std::size_t i, std::uint64_t agora);

    std::shared_ptr<const Cena> cena_;
    std::vector<Ativa> ativas_;
    std::vector<Vigia> vigias_;
    std::uint64_t ordem_ = 0;
};

} // namespace pngtube
