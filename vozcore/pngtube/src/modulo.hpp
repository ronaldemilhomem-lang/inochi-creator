#pragma once

#include "acervo.hpp"
#include "animacao.hpp"
#include "desenho.hpp"
#include "fila.hpp" // a mesma fila sem travas do motor
#include "ritmo.hpp"
#include "saida.hpp"
#include "voz.hpp"

#include <atomic>
#include <cstdint>
#include <mutex>
#include <optional>
#include <span>
#include <string_view>
#include <thread>
#include <vector>

namespace pngtube {

vp_status para_status(Falha f);

// Uma thread entrega os eventos, outra os usa. A única ligação entre elas é a
// fila, então o desenho nunca atrasa a análise da voz.
class Modulo {
public:
    using AbrirPlaca = std::unique_ptr<Desenhista> (*)(bool aceitar_imitada);
    explicit Modulo(std::uint32_t por_segundo, AbrirPlaca abrir_placa = criar_desenhista_gpu); // os testes trocam a placa por uma que falha
    ~Modulo();
    Modulo(const Modulo&) = delete;
    Modulo& operator=(const Modulo&) = delete;

    bool publicar(std::span<const vp_evento> eventos) noexcept;
    bool avancar(std::uint32_t ms); // falso quando o módulo anda sozinho
    vp_voz voz() const;
    vp_estado estado() const;

    vp_status carregar(std::string_view json, vp_carga& carga, const vp_desenho* desenho = nullptr); // vazio tira o personagem
    vp_status definir_desenho(const vp_desenho& d);
    void pausar(bool pausar);
    void executar(std::uint32_t comando);
    void ativar(std::uint32_t expressao);
    void segurar(std::int32_t expressao);
    void trocar(std::int32_t expressao);
    void cancelar(std::int32_t expressao);
    void apertar(std::uint32_t tecla);
    void piscar();
    std::uint32_t ler_expressoes(std::span<std::uint32_t> marcas) const; // quantas há
    void pedir_previa(std::uint32_t largura, std::uint32_t altura);
    void definir_saida(std::string nome); // vazio desliga
    vp_saida saida() const;
    vp_status ler_previa(std::span<std::uint8_t> pontos, std::uint32_t& largura, std::uint32_t& altura, std::uint64_t& numero) const;

private:
    struct Recebido {
        vp_evento evento;
        Relogio::time_point quando;
    };

    struct Pedido {
        enum { executar, ativar, cancelar, segurar, trocar, pausar, tecla, piscar } tipo;
        std::int32_t valor;
    };
    // Um personagem com as imagens dele, pronto para trocar de uma vez.
    struct Palco {
        std::shared_ptr<const Cena> cena;
        Figuras figuras;
        std::vector<std::shared_ptr<Figura>> adiadas;
    };

    void rodar();
    void passo(std::uint64_t agora_ms);
    void atender(std::uint64_t agora_ms);
    void desenhar();
    void buscar_imagens();
    bool garantir_desenhista();
    bool serve(const vp_desenho& d) const;
    vp_status montar(std::shared_ptr<const Cena> cena, vp_carga& carga, const vp_desenho& desenho);
    void tela(const Cena& cena, int& largura, int& altura) const;
    void tamanho(const Cena& cena, int& largura, int& altura) const;

    vozcore::Fila<Recebido> fila_{1024}; // cerca de 8 s de voz
    std::atomic<std::uint64_t> descartados_{0};
    const bool manual_;
    const AbrirPlaca abrir_placa_;
    std::atomic<std::uint32_t> por_segundo_;
    std::uint64_t manual_ms_ = 0;

    // Só da thread que avança.
    Voz voz_;
    Animador animador_;
    Palco palco_;
    std::uint64_t instante_ = 0;
    std::vector<int> proximas_;
    std::vector<std::uint32_t> marcas_;
    vp_desenho usando_{};
    std::unique_ptr<Desenhista> desenhista_;
    Quadro ultimo_;
    bool refazer_ = true;
    int faltam_copias_ = 0; // a placa entrega a prévia um quadro depois
    int falhas_seguidas_ = 0;
    std::uint32_t previa_largura_ = 0, previa_altura_ = 0;
    Pontos copia_da_previa_;
    vp_estado e_{};
    std::unique_ptr<Saida> saida_;
    vp_saida s_{};
    std::uint64_t segundo_ = 0;
    std::uint32_t passos_no_segundo_ = 0;
    float espera_ = 0, maior_espera_ = 0;
    mutable std::mutex trava_; // protege só a cópia que é lida de fora
    vp_voz copia_;
    vp_estado copia_do_estado_{};
    vp_saida copia_da_saida_{};
    std::vector<std::uint32_t> copia_das_marcas_;
    std::optional<std::string> nova_saida_;
    std::optional<Palco> novo_palco_;
    vp_desenho desenho_{0, 0, 30, VP_MODO_AUTOMATICO, 128, 0, 0};
    bool novo_desenho_ = true;
    std::uint32_t pedida_largura_ = 0, pedida_altura_ = 0;
    std::vector<Pedido> pedidos_;
    Pontos previa_;
    std::uint64_t numero_da_previa_ = 0;

    std::mutex carga_; // uma carga de cada vez, sem parar o desenho
    std::shared_ptr<const Cena> cena_;
    Acervo acervo_{128U << 20U};

    Carregador carregador_;
    std::atomic<bool> parar_{false};
    std::thread thread_;
};

} // namespace pngtube
