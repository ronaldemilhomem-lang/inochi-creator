#pragma once

#include <atomic>
#include <chrono>
#include <memory>
#include <mutex>
#include <string>
#include <string_view>
#include <thread>

using Relogio = std::chrono::steady_clock;

struct Estado {
    bool conectado = false;
    bool falando = false;
    float volume = -100; // dBFS
    std::string fonema, entonacao, palavra;
    Relogio::time_point ultima_voz, ultima_palavra;
};

// Lê a conexão local do VozCore em uma thread própria e se reconecta sozinho.
// Todas as fontes do OBS dividem o mesmo leitor.
class Leitor {
public:
    static std::shared_ptr<Leitor> comum();
    Leitor();
    ~Leitor();
    Leitor(const Leitor&) = delete;
    Leitor& operator=(const Leitor&) = delete;

    // Sem mensagens de voz há meio segundo, o estado volta ao silêncio.
    Estado estado() const;

private:
    void rodar();
    void ler_conexao();
    void receber(std::string_view linha);

    mutable std::mutex trava_;
    Estado estado_;
    std::atomic<bool> parar_{false};
#if defined(_WIN32)
    void* aviso_ = nullptr; // evento que interrompe as esperas
#else
    int aviso_[2] = {-1, -1};
#endif
    std::thread thread_;
};
