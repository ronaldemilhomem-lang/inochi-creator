#include "conferir.hpp"
#include "modulo.hpp"

#include <algorithm>
#include <cstring>
#include <limits>
#include <string>
#include <string_view>
#include <thread>

using namespace pngtube;

namespace {

void escrever(vp_evento& e, std::string_view som) { *std::copy(som.begin(), som.end(), e.som) = 0; }

vp_evento quadro(bool voz, float volume, const char* som = "") {
    vp_evento e{};
    e.tipo = VP_QUADRO;
    e.voz = voz ? 1 : 0;
    e.volume_dbfs = volume;
    e.frequencia_hz = voz ? 140.0F : 0.0F;
    e.entonacao = voz ? VP_ENTONACAO_SUBINDO : 0;
    escrever(e, som);
    return e;
}

void o_estado_segue_os_eventos() {
    Modulo m(0);
    CONFERIR(m.voz().volume_dbfs == -120);
    for (int i = 0; i < 20; ++i) {
        const auto e = quadro(true, -18, "ɐ̃");
        CONFERIR(m.publicar({&e, 1}));
        m.avancar(10);
    }
    auto v = m.voz();
    CONFERIR(v.ativa == 1 && v.falando == 1 && v.quadros == 20);
    CONFERIR(v.fala_ms == 190 && v.calado_ms == 0);
    CONFERIR(v.volume_dbfs == -18 && v.frequencia_hz == 140 && v.entonacao == VP_ENTONACAO_SUBINDO);
    CONFERIR(std::string(v.som) == "ɐ̃");

    vp_evento f{};
    f.tipo = VP_FONEMA;
    escrever(f, "a");
    f.confianca = 0.8F;
    m.publicar({&f, 1});
    escrever(f, "ʃ");
    f.rejeitado = 1; // conta, mas não toma o lugar do que era confiável
    m.publicar({&f, 1});
    vp_evento p{};
    p.tipo = VP_PALAVRA;
    p.palavra = 7;
    p.confianca = 0.9F;
    m.publicar({&p, 1});
    m.avancar(0);
    v = m.voz();
    CONFERIR(v.fonemas == 2 && std::string(v.som_confirmado) == "a" && perto(v.confianca_do_som, 0.8, 1e-6));
    CONFERIR(v.palavras == 1 && v.palavra == 7 && perto(v.confianca_da_palavra, 0.9, 1e-6));

    auto q = quadro(false, -60);
    q.silencio = 1;
    m.publicar({&q, 1});
    m.avancar(10);
    m.avancar(200);
    v = m.voz();
    CONFERIR(v.falando == 0 && v.silencio == 1 && v.fala_ms == 0 && v.calado_ms == 200);
}

void microfone_parado_fecha_a_boca() {
    Modulo m(0);
    const auto e = quadro(true, -10, "a");
    m.publicar({&e, 1});
    m.avancar(10);
    m.avancar(500);
    CONFERIR(m.voz().falando == 1);
    m.avancar(1);
    const auto v = m.voz();
    CONFERIR(v.ativa == 0 && v.falando == 0 && v.volume_dbfs == -120 && v.som[0] == 0 && v.frequencia_hz == 0);
}

void valores_absurdos_nao_passam() {
    Modulo m(0);
    vp_evento e = quadro(true, std::numeric_limits<float>::quiet_NaN());
    e.frequencia_hz = std::numeric_limits<float>::infinity();
    e.entonacao = 99;
    std::memset(e.som, 'x', sizeof e.som); // sem o zero do fim
    m.publicar({&e, 1});
    e.tipo = 1234;
    m.publicar({&e, 1});
    m.avancar(10);
    const auto v = m.voz();
    CONFERIR(v.volume_dbfs == -120 && v.frequencia_hz == 0 && v.entonacao == 0);
    CONFERIR(std::strlen(v.som) == 11 && v.quadros == 1);
}

void fila_cheia_conta_a_perda() {
    Modulo m(0);
    const std::vector<vp_evento> muitos(1500, quadro(true, -20));
    CONFERIR(!m.publicar(muitos));
    m.avancar(10);
    CONFERIR(m.voz().quadros == 1024 && m.voz().descartados == 476);
    CONFERIR(m.publicar({muitos.data(), 100}));
}

// Duas threads de verdade: tudo chega, e entregar nunca espera pelo desenho.
void entrega_entre_threads() {
    Modulo m(60);
    CONFERIR(!m.avancar(1));
    double maior_us = 0;
    for (int i = 0; i < 100; ++i) {
        const auto e = quadro(i % 2 == 0, -20);
        const auto antes = Relogio::now();
        CONFERIR(m.publicar({&e, 1}));
        maior_us = std::max(maior_us, std::chrono::duration<double, std::micro>(Relogio::now() - antes).count());
        std::this_thread::sleep_for(std::chrono::milliseconds(5));
    }
    std::this_thread::sleep_for(std::chrono::milliseconds(200));
    const auto v = m.voz();
    CONFERIR(v.quadros == 100 && v.descartados == 0);
    std::printf("Espera do evento com 60 atualizações por segundo: média %.1f ms, maior %.1f ms; entrega em até %.0f us\n",
                static_cast<double>(v.espera_ms), static_cast<double>(v.maior_espera_ms), maior_us);
}

} // namespace

void testes_voz() {
    o_estado_segue_os_eventos();
    microfone_parado_fecha_a_boca();
    valores_absurdos_nao_passam();
    fila_cheia_conta_a_perda();
    entrega_entre_threads();
}
