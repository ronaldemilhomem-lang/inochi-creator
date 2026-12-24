#pragma once

#include "fonemas.hpp"
#include "mfcc.hpp"

#include <array>
#include <cstdint>
#include <memory>
#include <optional>
#include <span>
#include <string>
#include <utility>
#include <vector>

namespace vozcore {

// Rede com todas as formas de dizer uma sequência de fonemas.
struct Rede {
    static constexpr std::uint16_t entrada = 0xFFFF; // "vem do começo"
    std::vector<std::uint8_t> estado;                // estado do modelo em cada nó
    std::vector<std::vector<std::uint16_t>> antes;   // de quais nós se chega, sem contar ele mesmo
    std::vector<std::uint16_t> saidas;
    std::uint32_t minimo_de_fonemas = 0;

    // Formas separadas por vírgula, como "você, ocê"; "/ʃ/" indica um fonema direto.
    static Rede criar(const std::string& pronuncia); // `estado` vazio se não há som
};

// Alinha uma rede com T quadros de notas ([T][estados]). Devolve o nó de cada
// quadro, ou vazio se o trecho é curto demais.
std::vector<std::uint16_t> alinhar(const Rede& rede, std::span<const float> logs, std::size_t estados);

// Uma gravação da pessoa: MFCC já normalizados, [quadros][13], com `lado`
// quadros de margem em cada ponta. Não dá para ouvir a voz a partir disto.
using Amostra = std::vector<float>;

struct Exemplo {
    std::string pronuncia;
    Amostra amostra;
};

// Modelo treinado por treinamento/treinar_fonemas.py. Só leitura depois de
// carregado, então pode ser usado por várias threads.
struct ModeloFonetico {
    static std::shared_ptr<const ModeloFonetico> carregar(const std::string& caminho); // nulo se inválido

    // Verossimilhança de cada estado (3 por fonema) para um vetor já projetado.
    void pontuar(std::span<const float> x, std::span<float> logs) const noexcept;
    void projetar(std::span<const float> emenda, std::span<float> x) const noexcept;

    // Projeta uma amostra: [quadros sem a margem][dimensao].
    std::vector<float> preparar(const Amostra& amostra) const;
    // Cópia com as médias puxadas para a voz da pessoa (MAP). Quem não aparece
    // nos exemplos fica como estava, então poucos exemplos já servem. Nulo se a conta
    // não deu números válidos.
    std::shared_ptr<const ModeloFonetico> adaptar(std::span<const Exemplo> exemplos) const;

    std::size_t estados = 0;
    std::size_t misturas = 0;
    std::size_t dimensao = 0;
    std::size_t lado = 0; // quadros de contexto de cada lado
    std::vector<float> media_inicial, projecao, desvio, transicao, fica, sai, constante, media, precisao;
    float escala = 1, base = 0; // calibração da confiança dos fonemas
    // E das palavras: dentro de uma frase e ditas sozinhas. Ver Vocabulario::notas.
    std::array<float, 8> palavra{}, isolada{};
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
    void trocar_modelo(std::shared_ptr<const ModeloFonetico> modelo) { modelo_ = std::move(modelo); }
    // Som decidido por último, com o atraso fixo; 0 em silêncio.
    std::uint8_t atual() const noexcept { return aberto_ ? atual_.fonema : std::uint8_t{0}; }

    // O som mais provável de `espera` quadros atrás, sem aguardar a decisão final. Erra mais
    // que `atual`; serve para a boca de um personagem, em que o atraso pesa mais que um engano.
    struct Palpite {
        std::uint8_t fonema = 0;
        float confianca = 0; // de 0 a 1, só pelo som desses quadros
    };
    Palpite palpite(std::size_t espera = espera_do_palpite) const noexcept;
    static constexpr std::size_t espera_do_palpite = 2;

    // Dados do último quadro pontuado, para o vocabulário. `pontuou` diz se o
    // último `processar` chegou a pontuar um quadro.
    bool pontuou() const noexcept { return recebidos_ > modelo_->lado; }
    std::span<const float> logs() const noexcept { return logs_; }
    std::span<const float> projetado() const noexcept { return x_; }
    const Mfcc& mfcc_central() const noexcept { return contexto_[modelo_->lado]; }
    const std::vector<float>& media() const noexcept { return media_; }
    void usar_media(const std::vector<float>& media, std::uint32_t vistos) noexcept { media_ = media; vistos_ = vistos; }
    std::uint32_t vistos() const noexcept { return vistos_; }
    float ganho() const noexcept { return ganho_; }
    bool em_silencio() const noexcept { return em_silencio_; }

    // Peso das probabilidades de sequência e custo de trocar de fonema.
    float peso_da_sequencia = 4;
    float custo_de_troca = 2;
    float custo_sem_voz = 12;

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
    bool em_silencio_ = true;
    float ganho_ = 0;
    FonemaOuvido atual_;
    std::array<float, fonemas.size()> soma_{};
};

} // namespace vozcore
