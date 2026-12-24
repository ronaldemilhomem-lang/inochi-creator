// Falhas de microfone SIMULADAS por uma fonte controlada. Conferem a lógica de
// reconexão; não substituem o teste com um microfone de verdade.
#include "canais.hpp"
#include "captura.hpp"
#include "conferir.hpp"

#include <chrono>
#include <cmath>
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
    std::atomic<bool> vazio{false}; // avisa que há som, mas não entrega nada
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
        mono.clear();
        if (r_.vazio) return Leitura::audio;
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

void driver_que_avisa_sem_entregar_som_eh_reaberto() {
    Roteiro r;
    r.vazio = true;
    Motor motor;
    Captura captura(motor, [&r]() -> Abertura { return {std::make_unique<Falsa>(r, 48000), 0}; });
    CONFERIR(esperar([&] { return captura.estado().reconexoes == 1; }));
    CONFERIR(captura.estado().taxa_hz == 48000);
    r.vazio = false;
    CONFERIR(esperar([&] { return captura.estado().estado == VZ_CAPTURA_ATIVA; }));
}

// O volume de um tom de 200 Hz depois de juntar os canais, no último meio segundo.
double juntar(unsigned taxa, std::vector<float> ganhos) {
    Canais canais(ganhos.size(), taxa);
    std::vector<float> quadro(ganhos.size());
    double soma = 0;
    float antes = 0;
    float maior_salto = 0;
    for (unsigned i = 0; i < 2 * taxa; ++i) {
        const auto x = static_cast<float>(0.1 * std::sin(2 * 3.14159265358979 * 200 * i / taxa));
        for (std::size_t c = 0; c < quadro.size(); ++c) quadro[c] = ganhos[c] * x;
        const float y = canais.juntar(quadro.data());
        maior_salto = std::max(maior_salto, std::abs(y - antes));
        antes = y;
        if (i >= 3 * taxa / 2) soma += y * y;
    }
    CONFERIR(maior_salto < 0.1 * 2 * 3.15 * 200 / taxa * 1.5); // sem estalo na troca
    return std::sqrt(2 * soma / (0.5 * taxa)) / 0.1;
}

void canais_mudos_ou_invertidos_nao_tiram_volume() {
    for (const unsigned taxa : {8000U, 16000U, 44100U, 48000U, 96000U, 192000U}) {
        CONFERIR(perto(juntar(taxa, {1}), 1, 0.01));
        CONFERIR(perto(juntar(taxa, {1, 1}), 1, 0.01));
        CONFERIR(perto(juntar(taxa, {1, 0}), 1, 0.01)); // microfone só na entrada 1 da placa
        CONFERIR(perto(juntar(taxa, {0, 1}), 1, 0.01));
        CONFERIR(perto(juntar(taxa, {1, -1}), 1, 0.01)); // um canal é o outro invertido
        CONFERIR(perto(juntar(taxa, {0, 0, 0, 0, 0, 1, 0, 0}), 1, 0.01));
        CONFERIR(perto(juntar(taxa, {1, 0.8F}), 0.9, 0.01)); // parecidos: a média de sempre
    }
    Canais canais(2, 48000);
    const float ruim[2] = {NAN, INFINITY};
    CONFERIR(canais.juntar(ruim) == 0);
}

} // namespace

void testes_captura() {
    driver_que_avisa_sem_entregar_som_eh_reaberto();
    canais_mudos_ou_invertidos_nao_tiram_volume();
    reconecta_pausa_e_para();
    ligar_de_novo_mede_o_tempo_certo();
    para_na_hora_mesmo_sem_microfone();
}
