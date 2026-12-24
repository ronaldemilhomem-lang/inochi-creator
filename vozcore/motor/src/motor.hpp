#pragma once

#include "analise.hpp"
#include "fila.hpp"
#include "mfcc.hpp"
#include "palavras.hpp"
#include "reamostrador.hpp"
#include "reconhecedor.hpp"
#include "tratamento.hpp"
#include "voz.hpp"
#include "vozcore/vozcore.h"

#include <atomic>
#include <cstdint>
#include <memory>
#include <mutex>
#include <optional>
#include <span>
#include <string>
#include <vector>

namespace vozcore {

std::int64_t agora_ns() noexcept; // mesmo relógio dos horários do WASAPI

// Lado de quem entrega áudio: converte para 16 kHz e põe na fila. Cada pedaço
// leva uma marca com horário e saturação, lida depois junto com as amostras.
class Entrada;

struct Marca {
    std::uint64_t fim = 0;      // total de amostras a 16 kHz até o fim do pedaço
    std::int64_t tempo_ns = 0;  // quando o som chegou ao microfone; 0 = sem relógio
    std::uint32_t invalidas = 0;
    std::uint8_t saturou = 0;
    std::uint8_t descontinuidade = 0;
    std::uint8_t recomeco = 0; // outra captura: nada continua do som anterior
};

class Motor {
public:
    Motor();

    // Consumidor: trata e mede os quadros completos.
    std::uint32_t processar();

    // Estas podem ser chamadas com o processamento em andamento.
    void usar_modelo(std::shared_ptr<const ModeloFonetico> modelo);
    bool adaptar(std::span<const Exemplo> exemplos); // false sem modelo
    std::vector<float> adaptacao() const; // as médias em uso; vazio sem modelo
    bool usar_adaptacao(std::span<const float> medias);
    std::shared_ptr<const ModeloFonetico> modelo() const; // o original
    bool cadastrar(std::uint32_t id, const std::string& pronuncia, const std::vector<Amostra>& amostras);
    void remover(std::uint32_t id);
    void media_atual(std::vector<float>& media, std::uint32_t& vistos) const;

    Fila<float> audio{2 * taxa_interna};
    Fila<Marca> marcas{8192};
    Fila<vz_quadro> quadros{1024};
    Fila<vz_fonema> sons{1024};
    Fila<vz_palavra> palavras{256};
    Fila<float> gravacao{4 * taxa_interna};
    std::atomic<bool> gravando{false};
    std::atomic<float> confianca_minima{0.5F};
    std::atomic<float> confianca_das_palavras{0.7F};
    std::atomic<std::uint64_t> amostras_descartadas{0};
    std::atomic<std::uint64_t> quadros_descartados{0};
    std::atomic<float> ganho_db{0};
    std::atomic<std::uint32_t> filtro{VZ_FILTRO_GRAVES};
    std::atomic<std::uint32_t> rigor{2};
    std::atomic<std::uint32_t> aviso{0}; // muda quando há áudio novo
    std::uint64_t escritas = 0; // só de quem entrega áudio; continua de uma captura para outra

private:
    void tratar(vz_quadro& q, bool recomecar) noexcept;
    bool trocar(const std::shared_ptr<const ModeloFonetico>& base, std::shared_ptr<const ModeloFonetico> novo);
    void entregar(const std::optional<FonemaOuvido>& ouvido) noexcept;

    Quadro bruto_{};
    Quadro tratado_{};
    FiltroDeGraves graves_;
    DetectorDeVoz voz_;
    RedutorDeRuido redutor_;
    Analisador analisador_;
    ExtratorMfcc mfcc_;
    // Protege o reconhecimento contra trocas de modelo e de vocabulário. A thread
    // de captura nunca passa por aqui.
    mutable std::mutex trava_;
    std::shared_ptr<const ModeloFonetico> original_, em_uso_;
    std::optional<Reconhecedor> reconhecedor_;
    std::optional<Vocabulario> vocabulario_;
    std::uint64_t inicio_do_reconhecedor_ = 0;
    std::uint32_t som_anterior_ = 0;
    std::uint32_t filtro_atual_ = VZ_FILTRO_GRAVES;
    std::uint64_t consumidas_ = 0;
    std::uint64_t numero_ = 0;
};

class Entrada {
public:
    Entrada(Motor& motor, std::uint32_t taxa_hz);

    // Devolve false se a fila encheu e parte do áudio se perdeu.
    bool escrever(std::span<const float> amostras, std::int64_t tempo_ns) noexcept;
    void marcar_descontinuidade() noexcept { descontinuidade_ = true; }
    void marcar_recomeco() noexcept { recomeco_ = true; }
    void trocar_taxa(std::uint32_t taxa_hz);

private:
    Motor& motor_;
    Reamostrador reamostrador_;
    std::vector<float> limpo_;
    std::vector<float> convertido_;
    std::size_t pedaco_;
    std::uint32_t taxa_hz_;
    std::uint32_t invalidas_ = 0;
    bool saturou_ = false;
    bool descontinuidade_ = false;
    bool recomeco_ = false;
};

} // namespace vozcore
