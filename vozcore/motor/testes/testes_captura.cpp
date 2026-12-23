// Falhas de microfone SIMULADAS por uma fonte controlada. Conferem a lógica de
// reconexão; não substituem o teste com um microfone de verdade.
#include "captura.hpp"
#include "conferir.hpp"

#include <chrono>
#include <memory>
#include <thread>

namespace {

using namespace vozcore;
using namespace std::chrono_literals;

struct Roteiro {
    std::atomic<int> aberturas{0};
    std::atomic<int> abertas{0};
    std::atomic<bool> ausente{false};
    std::atomic<bool> cair{false};
    std::atomic<std::uint64_t> entregues{0}; // em amostras a 16 kHz
};

// Entrega 10 ms de áudio a cada 10 ms de relógio, como um microfone.
class Falsa final : public FonteDeAudio {
public:
    Falsa(Roteiro& r, std::uint32_t taxa) : r_(r), taxa_(taxa) { ++r_.abertas; }
    ~Falsa() override { --r_.abertas; }
    Formato formato() const override { return {taxa_, 2}; }
    Leitura ler(std::vector<float>& mono, std::int64_t& tempo, bool&, std::uint32_t) override {
        std::this_thread::sleep_until(proximo_);
        proximo_ += 10ms;
        if (r_.cair.exchange(false)) return Leitura::perdida;
        mono.assign(taxa_ / 100, 0.1F);
        tempo = agora_ns() - 10'000'000;
        r_.entregues += 160;
        return Leitura::audio;
    }

private:
    Roteiro& r_;
    std::uint32_t taxa_;
    std::chrono::steady_clock::time_point proximo_ = std::chrono::steady_clock::now();
};

template <typename F>
bool esperar(F pronto, std::chrono::milliseconds limite = 5s) {
    const auto fim = std::chrono::steady_clock::now() + limite;
    while (!pronto()) {
        if (std::chrono::steady_clock::now() > fim) return false;
        std::this_thread::sleep_for(2ms);
    }
    return true;
}

void reconecta_pausa_e_para() {
    Roteiro r;
    r.ausente = true;
    Motor motor;
    {
        Captura captura(motor, [&r]() -> Abertura {
            const int vez = ++r.aberturas;
            if (r.ausente) return {nullptr, 1234};
            // A segunda conexão muda de taxa, como ao trocar de microfone.
            return {std::make_unique<Falsa>(r, vez % 2 == 0 ? 48000 : 44100), 0};
        });
        // Sem microfone: avisa, guarda o erro e continua tentando.
        CONFERIR(esperar([&] { return captura.estado().estado == VZ_CAPTURA_RECONECTANDO; }));
        CONFERIR(captura.estado().ultimo_erro == 1234);
        r.ausente = false;
        CONFERIR(esperar([&] { return captura.estado().estado == VZ_CAPTURA_ATIVA; }));
        CONFERIR(captura.estado().canais == 2);
        CONFERIR(esperar([&] { return r.entregues > 160 * 20; }));

        r.cair = true;
        CONFERIR(esperar([&] { return captura.estado().reconexoes == 1; }));
        CONFERIR(esperar([&] { return captura.estado().estado == VZ_CAPTURA_ATIVA; }));

        // A pausa precisa soltar o microfone.
        captura.pausar(true);
        CONFERIR(esperar([&] { return captura.estado().estado == VZ_CAPTURA_PAUSADA && r.abertas == 0; }));
        captura.pausar(false);
        CONFERIR(esperar([&] { return captura.estado().estado == VZ_CAPTURA_ATIVA; }));
        CONFERIR(captura.estado().reconexoes == 1);
    }
    CONFERIR(r.abertas == 0);

    std::vector<vz_quadro> q(1024);
    q.resize(motor.quadros.ler_ate(q));
    // Nenhuma perda calada: o que entrou saiu, menos o resto de quadro incompleto.
    CONFERIR(motor.amostras_descartadas == 0 && motor.quadros_descartados == 0);
    CONFERIR(perto(static_cast<double>(q.size()), static_cast<double>(r.entregues) / 160, 2));
    int quebras = 0;
    double pior = 0;
    for (const auto& x : q) {
        quebras += static_cast<int>(x.descontinuidade);
        pior = std::max<double>(pior, x.latencia_ms);
    }
    CONFERIR(quebras == 2); // a queda e a pausa
    CONFERIR(pior > 0 && pior < 500);
}

// Cada vez que a pessoa liga o microfone é uma captura nova no mesmo motor.
void ligar_de_novo_mede_o_tempo_certo() {
    Roteiro r;
    Motor motor;
    std::vector<vz_quadro> q(1024);
    for (int vez = 0; vez < 3; ++vez) {
        r.entregues = 0;
        {
            Captura captura(motor, [&r]() -> Abertura { return {std::make_unique<Falsa>(r, 48000), 0}; });
            CONFERIR(esperar([&] { return r.entregues > 160 * 40; }));
        }
        q.resize(1024);
        q.resize(motor.quadros.ler_ate(q));
        CONFERIR(q.size() > 30);
        for (const auto& x : q) {
            CONFERIR(x.latencia_ms >= 0 && x.latencia_ms < 500);
            CONFERIR(x.descontinuidade == 0); // recomeçar não é uma perda
        }
        // O som da vez anterior não continua nesta.
        if (!q.empty()) CONFERIR(q.front().duracao_ms == 10);
    }
}

void para_na_hora_mesmo_sem_microfone() {
    Motor motor;
    const auto inicio = std::chrono::steady_clock::now();
    {
        Captura captura(motor, [] { return Abertura{nullptr, 1}; });
        std::this_thread::sleep_for(300ms);
    }
    CONFERIR(std::chrono::steady_clock::now() - inicio < 1s);
}

} // namespace

void testes_captura() {
    reconecta_pausa_e_para();
    ligar_de_novo_mede_o_tempo_certo();
    para_na_hora_mesmo_sem_microfone();
}
