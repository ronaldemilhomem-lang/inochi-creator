#include "animacao.hpp"
#include "conferir.hpp"

#include <algorithm>
#include <set>
#include <string>
#include <string_view>

using namespace pngtube;

namespace {

// Uma cena com tantas imagens quantas forem pedidas; o arquivo não importa aqui.
std::string cena(int imagens, const std::string& resto) {
    std::string s = R"({"largura":100,"altura":100,"imagens":[)";
    for (int i = 0; i < imagens; ++i) s += (i > 0 ? "," : "") + std::string(R"({"arquivo":"x","largura":10,"altura":10})");
    return s + "]," + resto + "}";
}

struct Ensaio {
    Animador a;
    vp_voz voz{};
    std::uint64_t agora = 0;

    explicit Ensaio(const std::string& json) {
        auto c = Cena::ler(json);
        CONFERIR(c != nullptr);
        a.trocar_cena(c);
        voz.ativa = 1;
    }
    void falar(bool sim, float volume = -20) {
        voz.falando = sim ? 1 : 0;
        voz.volume_dbfs = sim ? volume : -90;
    }
    const Quadro& passar(std::uint64_t ms) {
        for (std::uint64_t t = 0; t < ms; t += 10) a.avancar(voz, agora += 10);
        return a.quadro();
    }
    void quadro_de_voz(const char* som, float confianca, float volume = -20, float hz = 150) {
        vp_evento e{};
        e.tipo = VP_QUADRO;
        e.voz = volume > -80 ? 1 : 0;
        e.volume_dbfs = volume;
        e.frequencia_hz = hz;
        e.confianca = confianca;
        const std::string_view s(som);
        std::copy(s.begin(), s.end(), e.som);
        a.receber(e, agora);
        passar(10);
    }
    void palavra(std::uint32_t n, float confianca = 0.9F, bool sozinha = false) {
        vp_evento e{};
        e.tipo = VP_PALAVRA;
        e.palavra = n;
        e.silencio = sozinha ? 1 : 0;
        e.confianca = confianca;
        a.receber(e, agora);
        passar(10);
    }
    int imagem(std::size_t i = 0) const { return a.quadro().itens.size() > i ? a.quadro().itens[i].a.imagem : -1; }
};

void duas_imagens_bastam() {
    Ensaio e(cena(2, R"("sequencias":[{"imagens":[0]},{"imagens":[1]}],"camadas":[{"silencio":0,"fala":1}])"));
    e.passar(10);
    CONFERIR(e.imagem() == 0);
    e.falar(true);
    e.passar(10);
    CONFERIR(e.imagem() == 1);
    e.falar(false);
    const auto antes = e.passar(10);
    CONFERIR(e.imagem() == 0);
    CONFERIR(e.passar(1000) == antes); // parado, nada muda e nada precisa ser desenhado
}

std::vector<int> tocar(int modo, int passos) {
    Ensaio e(cena(3, R"("sequencias":[{"imagens":[0,1,2],"porSegundo":10,"modo":)" + std::to_string(modo) + R"(}],"camadas":[{"silencio":0}])"));
    std::vector<int> v;
    for (int i = 0; i < passos; ++i) {
        e.passar(i == 0 ? 50 : 100);
        v.push_back(e.imagem());
    }
    return v;
}

void os_modos_de_repetir() {
    CONFERIR((tocar(0, 7) == std::vector{0, 1, 2, 0, 1, 2, 0}));
    CONFERIR((tocar(1, 6) == std::vector{0, 1, 2, 2, 2, 2}));
    CONFERIR((tocar(2, 9) == std::vector{0, 1, 2, 1, 0, 1, 2, 1, 0}));
    const auto v = tocar(3, 300);
    CONFERIR(std::set<int>(v.begin(), v.end()).size() == 3);
    CONFERIR(std::adjacent_find(v.begin(), v.end()) == v.end()); // sem repetir a mesma
}

void a_voz_acelera_e_a_pausa_para() {
    const auto quantas = [](float volume) {
        Ensaio e(cena(4, R"("sequencias":[{"imagens":[0,1,2,3],"porSegundo":10,"vozNaVelocidade":1}],"camadas":[{"silencio":0,"fala":0}])"));
        e.falar(true, volume);
        e.passar(500);
        int trocas = 0;
        for (int antes = e.imagem(), i = 0; i < 300; ++i) {
            e.passar(10);
            trocas += e.imagem() != antes ? 1 : 0;
            antes = e.imagem();
        }
        return trocas;
    };
    const int baixo = quantas(-40), alto = quantas(-12);
    CONFERIR(alto > baixo * 2 && baixo > 0);

    Ensaio e(cena(3, R"("sequencias":[{"imagens":[0,1,2],"porSegundo":20}],"camadas":[{"silencio":0,"movimentos":[{"gesto":0,"amplitude":5}]}])"));
    e.passar(100);
    e.a.pausar(true);
    const auto parado = e.passar(10);
    CONFERIR(e.passar(1000) == parado);
    e.a.pausar(false);
    CONFERIR(!(e.passar(200) == parado));
}

void a_transicao_mistura_as_duas() {
    Ensaio e(cena(2, R"("sequencias":[{"imagens":[0]},{"imagens":[1],"transicao":200,"curva":0}],"camadas":[{"silencio":0,"fala":1}])"));
    e.passar(50);
    e.falar(true);
    const auto& q = e.passar(110);
    CONFERIR(q.itens.size() == 1 && q.itens[0].a.imagem == 1 && q.itens[0].b.imagem == 0);
    CONFERIR(perto(q.itens[0].a.forca, 0.5, 0.06) && perto(q.itens[0].a.forca + q.itens[0].b.forca, 1, 1e-5));
    e.passar(150);
    CONFERIR(q.itens[0].b.imagem == -1 && q.itens[0].a.forca == 1);
}

void pisca_no_intervalo() {
    Ensaio e(cena(3, R"("sequencias":[{"imagens":[0]},{"imagens":[1]},{"imagens":[2],"porSegundo":8}],
        "camadas":[{"silencio":0,"fala":1,"piscada":2,"piscadaDe":1000,"piscadaAte":2000}])"));
    int piscadas = 0, fechado = 0;
    for (int i = 0, antes = 0; i < 6000; ++i) {
        e.passar(10);
        piscadas += e.imagem() == 2 && antes != 2 ? 1 : 0;
        fechado += e.imagem() == 2 ? 10 : 0;
        antes = e.imagem();
    }
    CONFERIR(piscadas >= 28 && piscadas <= 60);
    CONFERIR(perto(static_cast<double>(fechado) / piscadas, 125, 15));
    e.falar(true); // sem imagem de piscar falando, a boca continua
    for (int i = 0; i < 1000; ++i) {
        e.passar(10);
        if (e.imagem() != 1) { CONFERIR(false); break; }
    }
}

void os_movimentos_saem_e_voltam() {
    for (int gesto = 0; gesto <= 6; ++gesto) {
        Ensaio e(cena(1, R"("sequencias":[{"imagens":[0]}],"camadas":[{"silencio":0,"movimentos":[{"gesto":)" + std::to_string(gesto) + R"(,"quando":1,"amplitude":10,"periodo":400}]}])"));
        const auto parado = e.passar(100).itens[0].a.lugar;
        e.falar(true);
        bool mexeu = false, longe = false;
        for (int i = 0; i < 200; ++i) {
            const auto m = e.passar(10).itens[0].a.lugar;
            mexeu = mexeu || !(m == parado);
            longe = longe || std::abs(m.e - parado.e) > 40 || std::abs(m.f - parado.f) > 40 || !std::isfinite(m.a);
        }
        CONFERIR(mexeu && !longe);
        e.falar(false);
        CONFERIR(e.passar(2000).itens[0].a.lugar == parado);
    }
}

const char* bocas = R"("sequencias":[{"imagens":[0]},{"imagens":[1]},{"imagens":[2]},{"imagens":[3]},{"imagens":[4]}],
    "camadas":[{"silencio":0,"fala":1,"boca":[0,2,-1,-1,3,-1,-1,-1,-1,-1,-1,-1,4]}],
    "boca":{"confianca":0.4,"estabilidade":20,"duracaoMinima":50,"transicao":0,"sons":[{"som":"a","visema":1},{"som":"o","visema":4},{"som":"p","visema":7},{"som":"e","visema":2}]})";

void a_boca_segue_os_sons() {
    Ensaio e(cena(5, bocas));
    e.falar(true);
    for (int i = 0; i < 10; ++i) e.quadro_de_voz("a", 0.9F);
    CONFERIR(e.imagem() == 2);
    e.quadro_de_voz("o", 0.9F); // um quadro perdido no meio não troca
    CONFERIR(e.imagem() == 2);
    for (int i = 0; i < 10; ++i) e.quadro_de_voz("o", 0.9F);
    CONFERIR(e.imagem() == 3);
    for (int i = 0; i < 10; ++i) e.quadro_de_voz("p", 0.9F); // sem imagem para o P, a boca fecha
    CONFERIR(e.imagem() == 0);
    for (int i = 0; i < 10; ++i) e.quadro_de_voz("a", 0.2F); // sem certeza, a boca aberta comum
    CONFERIR(e.imagem() == 4);
    for (int i = 0; i < 10; ++i) e.quadro_de_voz("e", 0.9F); // sem imagem para o E, também
    CONFERIR(e.imagem() == 4);
    for (int i = 0; i < 10; ++i) e.quadro_de_voz("", 0, -90);
    CONFERIR(e.imagem() == 0);

    // Sem o reconhecimento de sons, a boca fecha nas quedas do volume.
    for (int i = 0; i < 80; ++i) e.quadro_de_voz("", 0, -20);
    CONFERIR(e.imagem() == 4);
    for (int i = 0; i < 10; ++i) e.quadro_de_voz("", 0, -40);
    CONFERIR(e.imagem() == 0);
    for (int i = 0; i < 10; ++i) e.quadro_de_voz("", 0, -20);
    CONFERIR(e.imagem() == 4);
    for (int i = 0; i < 30; ++i) e.quadro_de_voz("", 0, -90);

    // Trocando a cada 10 ms, a boca não treme.
    const auto antes = e.a.boca().trocas();
    for (int i = 0; i < 100; ++i) e.quadro_de_voz(i % 2 == 0 ? "a" : "o", 0.9F);
    CONFERIR(e.a.boca().trocas() - antes <= 2);
    e.voz.ativa = 0; // o microfone parou com a boca aberta
    e.falar(false);
    e.passar(10);
    CONFERIR(e.imagem() == 0);
}

const char* expressoes = R"("sequencias":[{"imagens":[0]},{"imagens":[1]},{"imagens":[2]},{"imagens":[3]}],
    "camadas":[{"silencio":0,"fala":1}],
    "expressoes":[{"prioridade":5,"duracao":500,"saidaMs":100,"trocas":[{"camada":0,"silencio":2,"fala":2}],"cor":[255,0,0],"corForca":0.5},
                  {"prioridade":1,"duracao":0,"trocas":[{"camada":0,"silencio":3,"fala":3}]}],
    "comandos":[{"palavras":[1],"intervalo":1000,"confianca":0.7,"expressoes":[0]},
                {"palavras":[2],"intervalo":0,"acao":1,"expressoes":[1]},
                {"palavras":[3,4],"janela":1000,"intervalo":0,"expressoes":[1]},
                {"palavras":[5],"intervalo":0,"acao":2,"expressoes":[1]},
                {"palavras":[6],"sozinha":true,"intervalo":0,"expressoes":[1]},
                {"gatilho":1,"limite":-15,"acima":true,"durante":100,"intervalo":0,"expressoes":[0]}])";

void as_palavras_mudam_a_expressao() {
    Ensaio e(cena(4, expressoes));
    e.passar(50);
    e.palavra(1, 0.5F);
    CONFERIR(e.imagem() == 0 && e.a.expressoes().sem_confianca == 1);
    e.palavra(1);
    CONFERIR(e.imagem() == 2 && e.a.expressoes().principal() == 0);
    e.passar(100);
    CONFERIR(perto(e.a.quadro().cor_forca, 0.5 * 110 / 150, 0.05));
    e.passar(300);
    CONFERIR(e.a.quadro().cor_forca == 0.5F);
    e.palavra(1);
    CONFERIR(e.a.expressoes().cedo_demais == 1);
    e.passar(200);
    CONFERIR(e.imagem() == 0 && e.a.expressoes().principal() == -1);
    e.passar(200);
    CONFERIR(e.a.quadro().cor_forca == 0);

    // A permanente fica por baixo da temporária e volta depois.
    e.palavra(2);
    e.passar(3000);
    CONFERIR(e.imagem() == 3);
    e.palavra(1);
    CONFERIR(e.imagem() == 2);
    e.passar(700);
    CONFERIR(e.imagem() == 3);
    e.palavra(2); // alternar desliga
    CONFERIR(e.imagem() == 0);

    // Uma frase precisa das palavras na ordem e perto uma da outra.
    e.palavra(4);
    e.palavra(3);
    CONFERIR(e.imagem() == 0);
    e.passar(1500);
    e.palavra(4);
    CONFERIR(e.imagem() == 0);
    e.palavra(3);
    e.passar(300);
    e.palavra(4);
    CONFERIR(e.imagem() == 3);
    e.palavra(5);
    CONFERIR(e.imagem() == 0);

    // No meio da conversa não conta; dita sozinha, sim.
    e.palavra(6);
    CONFERIR(e.imagem() == 0 && e.a.expressoes().no_meio == 1);
    e.palavra(6, 0.9F, true);
    CONFERIR(e.imagem() == 3);
    e.palavra(5);
    CONFERIR(e.imagem() == 0);

    // À mão, sem confiança nem intervalo.
    e.a.expressoes().executar(0, e.agora);
    e.passar(10);
    CONFERIR(e.imagem() == 2);
    e.a.expressoes().cancelar_tudo(e.agora);
    e.passar(10);
    CONFERIR(e.imagem() == 0);
    e.a.expressoes().executar(99, e.agora); // não existe
    e.a.expressoes().ativar(-3, e.agora);
    e.passar(10);
    CONFERIR(e.imagem() == 0);
}

void a_segurada_fica_enquanto_fala_e_edita() {
    const auto json = cena(4, expressoes);
    Ensaio e(json);
    auto& x = e.a.expressoes();
    x.segurar(0, e.agora);
    e.passar(5000); // a duração não conta
    CONFERIR(e.imagem() == 2);
    e.falar(true);
    e.passar(5000);
    CONFERIR(x.principal() == 0);
    // Editar o personagem troca a cena, e ela continua.
    e.a.trocar_cena(Cena::ler(json));
    e.passar(10);
    CONFERIR(x.principal() == 0);
    // Uma palavra dita não tira o que a pessoa está vendo, e soltar volta ao normal.
    x.ativar(1, e.agora);
    CONFERIR(x.principal() == 0);
    x.cancelar_tudo(e.agora);
    e.falar(false);
    e.passar(1000);
    CONFERIR(x.principal() == -1 && e.imagem() == 0);
    x.segurar(0, e.agora);
    x.segurar(1, e.agora);
    CONFERIR(x.principal() == 1);
    x.segurar(-1, e.agora);
    CONFERIR(x.principal() == -1);
    // Com outra lista de expressões, as posições já não dizem nada.
    x.segurar(0, e.agora);
    e.a.trocar_cena(Cena::ler(cena(4, R"("sequencias":[{"imagens":[0]}],"camadas":[{"silencio":0}])")));
    e.passar(10);
    CONFERIR(x.principal() == -1);
}

void o_volume_dispara_uma_vez() {
    Ensaio e(cena(4, expressoes));
    e.falar(true);
    for (int i = 0; i < 5; ++i) e.quadro_de_voz("", 0, -10);
    e.quadro_de_voz("", 0, -30); // um estalo curto não conta
    CONFERIR(e.a.expressoes().execucoes == 0);
    for (int i = 0; i < 200; ++i) e.quadro_de_voz("", 0, -10);
    CONFERIR(e.a.expressoes().execucoes == 1); // continuar gritando não repete
    for (int i = 0; i < 20; ++i) e.quadro_de_voz("", 0, -30);
    for (int i = 0; i < 20; ++i) e.quadro_de_voz("", 0, -10);
    CONFERIR(e.a.expressoes().execucoes == 2);
}

void as_camadas_andam_juntas() {
    Ensaio e(cena(3, R"("sequencias":[{"imagens":[0]},{"imagens":[1]},{"imagens":[2]}],
        "camadas":[{"silencio":0,"x":10,"opacidade":0.5},{"pai":0,"silencio":1,"y":5,"opacidade":0.5},{"silencio":2,"mascara":0},{"pai":0,"visivel":false,"silencio":1},
                   {"silencio":2,"vinculo":0,"vinculoForca":2}])"));
    const auto& q = e.passar(10);
    CONFERIR(q.itens.size() == 4);
    CONFERIR(perto(q.itens[1].a.lugar.e - q.itens[0].a.lugar.e, 0, 1e-4) && perto(q.itens[1].a.lugar.f - q.itens[0].a.lugar.f, 5, 1e-4));
    CONFERIR(q.itens[1].opacidade == 0.25F);
    CONFERIR(q.itens[2].mascara_ate - q.itens[2].mascara_de == 1 && q.mascaras[0].imagem == 0);
    CONFERIR(perto(q.itens[3].a.lugar.e - q.itens[2].a.lugar.e, 0, 1e-4)); // o vínculo segue o movimento, não o lugar

    // O cabelo de trás acompanha a cabeça, que é desenhada depois dele.
    Ensaio f(cena(2, R"("sequencias":[{"imagens":[0]},{"imagens":[1]}],"camadas":[{"pai":1,"silencio":0},{"silencio":1,"x":7}])"));
    const auto& r = f.passar(10);
    CONFERIR(r.itens.size() == 2 && r.itens[0].a.imagem == 0 && r.itens[0].a.lugar == r.itens[1].a.lugar);
    for (const char* circulo : {R"({"largura":9,"altura":9,"camadas":[{"pai":1},{"pai":0}]})", R"({"largura":9,"altura":9,"camadas":[{"pai":1},{"pai":2},{"pai":1}]})"})
        CONFERIR(Cena::ler(circulo) == nullptr);
}

} // namespace

void testes_animacao() {
    duas_imagens_bastam();
    os_modos_de_repetir();
    a_voz_acelera_e_a_pausa_para();
    a_transicao_mistura_as_duas();
    pisca_no_intervalo();
    os_movimentos_saem_e_voltam();
    a_boca_segue_os_sons();
    as_palavras_mudam_a_expressao();
    a_segurada_fica_enquanto_fala_e_edita();
    o_volume_dispara_uma_vez();
    as_camadas_andam_juntas();
}
