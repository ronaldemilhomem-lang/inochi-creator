#pragma once

#include "reconhecedor.hpp"

#include <array>
#include <cstdint>
#include <memory>
#include <optional>
#include <limits>
#include <span>
#include <string>
#include <utility>
#include <vector>

namespace vozcore {

// Distância DTW entre duas sequências, por quadro alinhado. As características
// têm variância 1 dentro de cada som, então a distância é comparável.
// Devolve infinito quando uma dura mais que o dobro da outra, ou quando passa do limite.
float distancia_dtw(std::span<const float> a, std::span<const float> b, std::size_t dimensao,
                    float limite = std::numeric_limits<float>::infinity());

// Quanto um trecho já alinhado soa como os fonemas esperados. Zero é perfeito.
struct NotaDosSons {
    float media = 0; // média, por fonema, da chance de cada som ser o esperado (log)
    float pior = 0;  // a menor dessas chances
    float fonemas = 0;
};
NotaDosSons notar_sons(const Rede& rede, std::span<const std::uint16_t> caminho, std::span<const float> chances, std::size_t sons_por_quadro);

// A chance (log) de cada fonema em um quadro, contra todos os outros, a partir das notas dos estados.
void chance_dos_sons(std::span<const float> logs, std::span<float> chance);

// Confere se uma amostra soa como a pronúncia dada. Nada se for curta demais ou inválida.
std::optional<NotaDosSons> conferir_amostra(const ModeloFonetico& modelo, const std::string& pronuncia, const Amostra& amostra);

struct PalavraOuvida {
    std::uint32_t id = 0;
    std::uint64_t inicio = 0; // quadro
    std::uint32_t duracao = 0;
    float confianca = 0;
    std::uint32_t segunda = 0; // outra palavra parecida no mesmo trecho; 0 se não houve
    // Indicadores que formam a confiança, úteis para diagnóstico.
    float folga = 0;    // ganho sobre o laço de fonemas, somado no trecho
    float media = 0;    // ver NotaDosSons
    float pior = 0;
    float fonemas = 0;
    float dtw = 0;
    bool isolada = false; // dita sozinha, entre dois silêncios
};

// Procura palavras cadastradas dentro da fala. Cada palavra disputa com o laço
// de fonemas: só aparece se explicar o som quase tão bem quanto ele. O que não
// está cadastrado não é escrito em lugar nenhum.
class Vocabulario {
public:
    explicit Vocabulario(std::shared_ptr<const ModeloFonetico> modelo);

    // Veja Rede::criar. Devolve false se não houver som na pronúncia ou se uma
    // amostra for inválida.
    bool cadastrar(std::uint32_t id, const std::string& pronuncia, const std::vector<Amostra>& amostras = {});
    void remover(std::uint32_t id);
    void reiniciar() noexcept;
    // Troca por uma versão adaptada do mesmo modelo; as palavras continuam.
    void trocar_modelo(std::shared_ptr<const ModeloFonetico> modelo) { modelo_ = std::move(modelo); }

    // Um quadro de `Reconhecedor`, com as notas de cada estado, o maior ganho do
    // laço, se ele está em silêncio, as características projetadas e o nível do som que acabou de entrar.
    std::optional<PalavraOuvida> processar(std::span<const float> logs, float ganho, bool silencio,
                                           std::span<const float> x, float nivel_dbfs);

    float folga_minima = -0.9F; // por quadro, em relação ao laço

private:
    static constexpr std::size_t historico = 512; // potência de 2; ~5 s
    static constexpr float queda_da_pausa_db = 20;
    static constexpr std::uint32_t espera = 20;   // quadros até confirmar

    static constexpr std::size_t maximo_por_quadro = 24;

    struct Palavra {
        std::uint32_t id = 0;
        Rede rede;
        std::vector<std::vector<float>> amostras; // já projetadas pelo modelo
        std::vector<float> nota, nova;
        std::vector<std::uint64_t> inicio, novo_inicio;
    };

    void medir(const Palavra& p, PalavraOuvida& o) const;
    void comparar(const Palavra& p, PalavraOuvida& o) const;
    void disputar(const PalavraOuvida& nova);
    bool aceitar(PalavraOuvida& o) const noexcept;

    std::shared_ptr<const ModeloFonetico> modelo_;
    std::vector<Palavra> palavras_;
    std::vector<float> logs_, chances_, x_; // anéis de `historico` quadros
    std::array<bool, historico> silencio_{};
    std::array<float, historico> nivel_{};
    std::vector<PalavraOuvida> candidatas_; // trechos que ainda esperam confirmação
    std::vector<std::pair<PalavraOuvida, const Palavra*>> novas_; // as que terminam neste quadro
    std::uint64_t tempo_ = 0;
};

} // namespace vozcore
