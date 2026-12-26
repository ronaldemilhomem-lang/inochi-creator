#pragma once

#include "desenho.hpp"
#include "vozcore/pngtube.h"
#include "vozcore/saida.hpp"

#include <string>

namespace pngtube {

// Entrega o personagem ao OBS. Só a thread do desenho usa.
class Saida {
public:
    explicit Saida(std::string nome) : nome_(std::move(nome)) {}
    ~Saida();
    Saida(const Saida&) = delete;
    Saida& operator=(const Saida&) = delete;

    // Dá sinal de vida e diz se há alguém mostrando o personagem.
    bool vigiada();
    // Verdadeiro quando quem lê chegou agora ou pediu outro meio: é preciso mandar tudo de novo.
    bool recomecar() { return std::exchange(recomecar_, false); }
    // Manda o que foi desenhado por último. Falso quando a placa falhou. Depois de um
    // desenho novo pode faltar uma chamada com `novo` falso: a placa entrega à memória
    // um quadro depois.
    bool mandar(Desenhista& d, bool novo, int largura, int altura, int tela_largura, int tela_altura, int por_segundo);
    bool falta() const { return falta_; }
    // Sem personagem, ou com o desenhista trocado.
    void esvaziar();

    void contar(vp_saida& e) const;

private:
    vozcore::saida::Cabecalho& ver() const { return *static_cast<vozcore::saida::Cabecalho*>(cabecalho_.dados()); }
    bool ligar(std::uint64_t agora);
    void anunciar(vozcore::saida::Meio meio, int largura, int altura, int tela_largura, int tela_altura, int por_segundo, const Texturas* t);

    std::string nome_;
    vozcore::saida::Memoria cabecalho_, pontos_;
    std::uint64_t tentar_ = 0;
    vozcore::saida::Meio meio_ = vozcore::saida::nenhum;
    int largura_ = 0, altura_ = 0, tela_largura_ = 0, tela_altura_ = 0, por_segundo_ = 0;
    std::string dos_pontos_;
    Pontos copia_;
    bool havia_leitor_ = false, recomecar_ = false, falta_ = false, ocupada_ = false, texturas_falharam_ = false;
    std::uint64_t enviados_ = 0;
};

} // namespace pngtube
