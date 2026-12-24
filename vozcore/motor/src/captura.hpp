#pragma once

#include "motor.hpp"

#include <atomic>
#include <condition_variable>
#include <cstdint>
#include <functional>
#include <memory>
#include <mutex>
#include <string>
#include <thread>
#include <vector>

namespace vozcore {

struct Formato {
    std::uint32_t taxa_hz = 0;
    std::uint32_t canais = 0;
};

enum class Leitura { audio, nada, perdida };

// Um microfone aberto. A implementação do Windows usa WASAPI; os testes usam
// uma fonte controlada, para provocar falhas que não dá para repetir à mão.
class FonteDeAudio {
public:
    virtual ~FonteDeAudio() = default;
    // Lê o que houver, já em mono. Espera até `espera_ms`.
    virtual Leitura ler(std::vector<float>& mono, std::int64_t& tempo_ns, bool& descontinuidade,
                        std::uint32_t espera_ms) = 0;
    virtual Formato formato() const = 0;
};

struct Abertura {
    std::unique_ptr<FonteDeAudio> fonte; // nulo quando falhou
    std::int32_t erro = 0;
};

// Chamada sempre na thread de captura, a cada tentativa de abrir o microfone.
using AbrirFonte = std::function<Abertura()>;

// Mantém o microfone aberto, reconecta quando ele some e processa o áudio em
// uma segunda thread, para que a captura nunca espere pela análise.
class Captura {
public:
    Captura(Motor& motor, AbrirFonte abrir);
    ~Captura();
    Captura(const Captura&) = delete;
    Captura& operator=(const Captura&) = delete;

    void pausar(bool sim);
    vz_captura estado() const noexcept;

private:
    void capturar();
    void processar();
    bool dormir(std::uint32_t ms); // false quando é hora de parar

    Motor& motor_;
    AbrirFonte abrir_;
    std::atomic<bool> parar_{false};
    std::atomic<bool> encerrar_analise_{false};
    std::atomic<bool> pausada_{false};
    std::atomic<std::uint32_t> estado_{VZ_CAPTURA_ABRINDO};
    std::atomic<std::uint32_t> taxa_{0};
    std::atomic<std::uint32_t> canais_{0};
    std::atomic<std::uint32_t> reconexoes_{0};
    std::atomic<std::int32_t> erro_{0};
    std::atomic<std::uint64_t> descontinuidades_{0};
    std::mutex trava_;
    std::condition_variable mudou_;
    std::thread captura_;
    std::thread analise_;
};

// Implementadas em captura_wasapi.cpp, ou em captura_ausente.cpp fora do Windows.
vz_status listar_microfones(std::vector<vz_microfone>& saida);
bool captura_disponivel() noexcept;
AbrirFonte abrir_microfone(std::string id);

// Prioridade de áudio para a thread atual, desfeita ao sair do escopo.
class PrioridadeDeAudio {
public:
    PrioridadeDeAudio() noexcept;
    ~PrioridadeDeAudio();
    PrioridadeDeAudio(const PrioridadeDeAudio&) = delete;
    PrioridadeDeAudio& operator=(const PrioridadeDeAudio&) = delete;

private:
    void* identificador_ = nullptr;
};

} // namespace vozcore
