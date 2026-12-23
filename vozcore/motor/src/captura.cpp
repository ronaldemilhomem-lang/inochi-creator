#include "captura.hpp"

#include <algorithm>
#include <chrono>
#include <exception>
#include <utility>

namespace vozcore {
namespace {
constexpr std::uint32_t primeira_espera_ms = 250;
constexpr std::uint32_t maior_espera_ms = 2000;
constexpr std::uint32_t leitura_ms = 100;
// Um microfone aberto entrega áudio o tempo todo, mesmo em silêncio.
constexpr std::uint32_t mudo_ms = 2000;
} // namespace

Captura::Captura(Motor& motor, AbrirFonte abrir) : motor_(motor), abrir_(std::move(abrir)) {
    analise_ = std::thread([this] { processar(); });
    try {
        captura_ = std::thread([this] { capturar(); });
    } catch (...) {
        encerrar_analise_ = true;
        motor_.aviso.fetch_add(1);
        motor_.aviso.notify_all();
        analise_.join();
        throw;
    }
}

Captura::~Captura() {
    {
        const std::lock_guard guarda(trava_);
        parar_ = true;
    }
    mudou_.notify_all();
    captura_.join(); // primeiro quem escreve, para a análise terminar o que restou
    encerrar_analise_ = true;
    motor_.aviso.fetch_add(1);
    motor_.aviso.notify_all();
    analise_.join();
}

void Captura::pausar(bool sim) {
    {
        const std::lock_guard guarda(trava_);
        pausada_ = sim;
    }
    mudou_.notify_all();
}

vz_captura Captura::estado() const noexcept {
    vz_captura c{};
    c.estado = estado_;
    c.taxa_hz = taxa_;
    c.canais = canais_;
    c.reconexoes = reconexoes_;
    c.ultimo_erro = erro_;
    c.descontinuidades = descontinuidades_;
    return c;
}

bool Captura::dormir(std::uint32_t ms) {
    std::unique_lock guarda(trava_);
    const bool pausada = pausada_;
    mudou_.wait_for(guarda, std::chrono::milliseconds(ms),
                    [&] { return parar_ || pausada_ != pausada; });
    return !parar_;
}

void Captura::capturar() {
    const PrioridadeDeAudio prioridade;
    Entrada entrada(motor_, taxa_interna);
    std::vector<float> mono;
    std::uint32_t espera = primeira_espera_ms;
    bool ja_abriu = false;
    while (!parar_) {
        if (pausada_) {
            estado_ = VZ_CAPTURA_PAUSADA;
            std::unique_lock guarda(trava_);
            mudou_.wait(guarda, [&] { return parar_ || !pausada_; });
            estado_ = VZ_CAPTURA_ABRINDO;
            continue;
        }
        Abertura abertura;
        try {
            abertura = abrir_();
            if (abertura.fonte) entrada.trocar_taxa(abertura.fonte->formato().taxa_hz);
        } catch (const std::exception&) { // por exemplo, falta de memória
            abertura.fonte.reset();
            abertura.erro = -1;
        }
        if (!abertura.fonte) {
            erro_ = abertura.erro;
            estado_ = VZ_CAPTURA_RECONECTANDO;
            if (!dormir(espera)) break;
            espera = std::min(espera * 2, maior_espera_ms);
            continue;
        }
        const auto formato = abertura.fonte->formato();
        taxa_ = formato.taxa_hz;
        canais_ = formato.canais;
        if (ja_abriu) entrada.marcar_descontinuidade();
        else entrada.marcar_recomeco();
        ja_abriu = true;

        std::uint32_t sem_audio = 0;
        auto ultimo_som = std::chrono::steady_clock::now();
        while (!parar_ && !pausada_) {
            std::int64_t tempo = 0;
            bool falha = false;
            const auto leitura = abertura.fonte->ler(mono, tempo, falha, leitura_ms);
            if (leitura == Leitura::nada) sem_audio += leitura_ms;
            // Há drivers que avisam sem parar, mas não entregam nada.
            const auto agora = std::chrono::steady_clock::now();
            if (leitura == Leitura::audio && !mono.empty()) ultimo_som = agora;
            const bool vazio = agora - ultimo_som >= std::chrono::milliseconds(mudo_ms);
            if (leitura == Leitura::perdida || sem_audio >= mudo_ms || vazio) {
                ++reconexoes_;
                estado_ = VZ_CAPTURA_RECONECTANDO;
                break;
            }
            if (leitura != Leitura::audio || mono.empty()) continue;
            sem_audio = 0;
            espera = primeira_espera_ms;
            estado_ = VZ_CAPTURA_ATIVA;
            if (falha) {
                ++descontinuidades_;
                entrada.marcar_descontinuidade();
            }
            entrada.escrever(mono, tempo);
        }
        abertura.fonte.reset();
        if (!parar_ && !pausada_ && !dormir(primeira_espera_ms)) break;
    }
    estado_ = VZ_CAPTURA_PARADA;
}

void Captura::processar() {
    const PrioridadeDeAudio prioridade;
    for (;;) {
        const auto visto = motor_.aviso.load(std::memory_order_acquire);
        const bool ultima = encerrar_analise_;
        motor_.processar();
        if (ultima) break;
        motor_.aviso.wait(visto, std::memory_order_acquire);
    }
}

} // namespace vozcore
