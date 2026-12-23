#pragma once

#include "fonemas.hpp"
#include "mfcc.hpp"

#include <array>
#include <cstdint>
#include <memory>
#include <optional>
#include <span>
#include <string>
#include <vector>

namespace vozcore {

// Modelo treinado por treinamento/treinar_fonemas.py. Só leitura depois de
// carregado, então pode ser usado por várias threads.
struct ModeloFonetico {
    static std::shared_ptr<const ModeloFonetico> carregar(const std::string& caminho); // nulo se inválido

    // Verossimilhança de cada estado (3 por fonema) para um vetor já projetado.
    void pontuar(std::span<const float> x, std::span<float> logs) const noexcept;
    void projetar(std::span<const float> emenda, std::span<float> x) const noexcept;

    std::size_t estados = 0;
    std::size_t misturas = 0;
    std::size_t dimensao = 0;
    std::size_t lado = 0; // quadros de contexto de cada lado
    std::vector<float> media_inicial, projecao, desvio, transicao, fica, sai, constante, media, precisao;
    float escala = 1, base = 0; // calibração da confiança
};

struct FonemaOuvido {
    std::uint8_t fonema = 0;     // índice em `fonemas`; 0 é silêncio
    std::uint64_t inicio = 0;    // quadro em que começou
    std::uint32_t duracao = 0;   // em quadros
    float confianca = 0;         // probabilidade estimada de estar certo
    std::uint8_t alternativa = 0; // segundo fonema mais provável
};

// Reconhece fonemas em fala contínua: Viterbi sobre um laço de fonemas, com as
// probabilidades de sequência do português. A resposta sai com atraso fixo.
class Reconhecedor {
public:
    static constexpr std::size_t atraso = 12; // quadros de espera antes de decidir

    explicit Reconhecedor(std::shared_ptr<const ModeloFonetico> modelo);

    // Recebe um quadro e devolve um fonema quando ele termina.
    std::optional<FonemaOuvido> processar(const Mfcc& mfcc, bool voz) noexcept;
    std::optional<FonemaOuvido> encerrar() noexcept;
    void reiniciar() noexcept;
    // Som decidido por último, com o atraso fixo; 0 em silêncio.
    std::uint8_t atual() const noexcept { return aberto_ ? atual_.fonema : std::uint8_t{0}; }

    // Peso das probabilidades de sequência e custo de trocar de fonema.
    float peso_da_sequencia = 3;
    float custo_de_troca = 0;
    float custo_sem_voz = 8;

private:
    static constexpr std::size_t historico = 32; // potência de 2, maior que atraso
    struct Passo {
        std::vector<std::uint8_t> volta;
        std::array<float, fonemas.size()> chance{}; // probabilidade de cada fonema neste quadro
    };

    std::optional<FonemaOuvido> decidir(std::uint64_t t, std::size_t estado) noexcept;
    std::optional<FonemaOuvido> fechar() noexcept;

    std::shared_ptr<const ModeloFonetico> modelo_;
    std::vector<float> media_;
    std::vector<Mfcc> contexto_;
    std::vector<bool> vozes_;
    std::vector<float> emenda_, x_, logs_, nota_, nova_;
    std::array<Passo, historico> passos_;
    std::uint64_t recebidos_ = 0; // quadros que entraram
    std::uint64_t tempo_ = 0;     // quadros já pontuados
    std::uint32_t vistos_ = 0;
    std::size_t estado_anterior_ = 0;
    bool aberto_ = false;
    FonemaOuvido atual_;
    std::array<float, fonemas.size()> soma_{};
};

} // namespace vozcore
