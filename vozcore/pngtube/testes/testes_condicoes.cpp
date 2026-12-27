// Animações quadro a quadro, piscadas e condições.
#include "ensaio.hpp"
#include "modulo.hpp"
#include "png.hpp"

#include <algorithm>
#include <chrono>
#include <set>
#include <thread>
#include <vector>

using namespace pngtube;
using namespace teste;

namespace {

// As imagens na ordem em que aparecem, com o tempo de cada uma.
std::vector<std::pair<int, int>> filmar(Ensaio& e, int ms, std::size_t camada = 0) {
    std::vector<std::pair<int, int>> v;
    for (int t = 0; t < ms; t += 10) {
        e.passar(10);
        const int i = e.imagem(camada);
        if (v.empty() || v.back().first != i) v.emplace_back(i, 0);
        v.back().second += 10;
    }
    return v;
}
std::vector<int> imagens(const std::vector<std::pair<int, int>>& v) {
    std::vector<int> r;
    for (const auto& [i, t] : v) r.push_back(i);
    return r;
}

void cada_imagem_tem_seu_tempo() {
    Ensaio e(cena(3, R"("sequencias":[{"imagens":[0,1,2],"duracoes":[100,30,250]}],"camadas":[{"silencio":0}])"));
    const auto v = filmar(e, 380 * 3);
    CONFERIR(v.size() >= 9);
    CONFERIR(perto(v[1].second, 30, 0.1) && perto(v[2].second, 250, 0.1) && perto(v[3].second, 100, 0.1));

    // Sem limite de quantidade: 300 imagens em ordem.
    std::string todas;
    for (int i = 0; i < 300; ++i) todas += (i > 0 ? "," : "") + std::to_string(i);
    Ensaio f(cena(300, R"("sequencias":[{"imagens":[)" + todas + R"(],"porSegundo":50}],"camadas":[{"silencio":0}])"));
    const auto w = imagens(filmar(f, 6000));
    bool em_ordem = w.size() >= 300;
    for (std::size_t i = 0; em_ordem && i < 300; ++i) em_ordem = w[i] == static_cast<int>(i);
    CONFERIR(em_ordem);
}

std::vector<int> com(const std::string& opcoes, int ms = 1200) {
    Ensaio e(cena(5, R"("sequencias":[{"imagens":[0,1,2,3,4],"porSegundo":10,)" + opcoes + R"(}],"camadas":[{"silencio":0}])"));
    return imagens(filmar(e, ms));
}

void entrada_meio_e_saida() {
    CONFERIR((com(R"("entrada":1,"saida":1)", 1000) == std::vector{0, 1, 2, 3, 1, 2, 3, 1, 2, 3}));
    CONFERIR((com(R"("inverso":true)", 700) == std::vector{4, 3, 2, 1, 0, 4, 3}));
    CONFERIR((com(R"("entrada":2,"inverso":true)", 900) == std::vector{0, 1, 4, 3, 2, 4, 3, 2, 4}));
    CONFERIR((com(R"("vezes":2)", 3000) == std::vector{0, 1, 2, 3, 4, 0, 1, 2, 3, 4})); // e fica na última
    CONFERIR((com(R"("modo":2,"vezes":1)", 3000) == std::vector{0, 1, 2, 3, 4, 3, 2, 1, 0}));
    CONFERIR((com(R"("modo":1,"inverso":true)", 3000) == std::vector{4, 3, 2, 1, 0}));
    CONFERIR((com(R"("entrada":5)", 3000) == std::vector{0, 1, 2, 3, 4})); // só entrada: para na última

    // Ao deixar de falar, as imagens de saída passam antes da próxima.
    const auto json = cena(6, R"("sequencias":[{"imagens":[0]},{"imagens":[1,2,3,4,5],"porSegundo":20,"entrada":1,"saida":2}],"camadas":[{"silencio":0,"fala":1}])");
    Ensaio e(json);
    e.passar(50);
    e.falar(true);
    e.passar(300);
    e.falar(false);
    auto v = filmar(e, 400);
    CONFERIR(imagens(v).size() == 3 && v[0].first == 4 && v[1].first == 5 && v[2].first == 0 && v[0].second == 50 && v[1].second == 50);
    // Voltar a falar no meio da saída volta para o miolo, sem piscar a imagem de repouso.
    e.falar(true);
    e.passar(200);
    e.falar(false);
    e.passar(30);
    e.falar(true);
    v = filmar(e, 200);
    CONFERIR(std::none_of(v.begin(), v.end(), [](const auto& x) { return x.first == 0 || x.first == 1; }));
}

void a_boca_nao_espera_a_passagem() {
    // Cada boca tem três imagens de entrada e três de saída, de 100 ms cada uma.
    Ensaio e(cena(14, R"("sequencias":[{"imagens":[0,1,2,3,4,5,6],"porSegundo":10,"entrada":3,"saida":3},{"imagens":[7,8,9,10,11,12,13],"porSegundo":10,"entrada":3,"saida":3}],
        "camadas":[{"silencio":0,"fala":0,"boca":[0,1,-1,-1,0]}],
        "boca":{"estabilidade":10,"duracaoMinima":10,"transicao":0,"sons":[{"som":"a","visema":1},{"som":"o","visema":4}]})"));
    e.falar(true);
    for (int i = 0; i < 100; ++i) e.quadro_de_voz("o", 0.9F);
    CONFERIR(e.imagem() == 3);
    int ms = 0;
    for (; ms < 1000 && e.imagem() != 10; ms += 10) e.quadro_de_voz("a", 0.9F);
    CONFERIR(ms <= 160); // com calma seriam 600
}

void a_piscada_nao_depende_da_fala() {
    // Os olhos são uma camada; a boca, outra. A piscada passa por três imagens.
    const auto json = [](const std::string& opcoes) {
        return cena(6, R"("sequencias":[{"imagens":[0]},{"imagens":[1]},{"imagens":[2]},{"imagens":[3,4,5,4,3],"duracoes":[20,20,60,20,20]}],
            "camadas":[{"silencio":0,"fala":1},{"silencio":2,"piscada":3,"piscadaFalando":3,)" + opcoes + "}]");
    };
    Ensaio e(json(R"("piscadaDe":1000,"piscadaAte":1000)"));
    e.falar(true);
    auto v = filmar(e, 5000, 1);
    int fechados = 0;
    for (std::size_t i = 1; i + 1 < v.size(); ++i)
        if (v[i].first == 5) {
            ++fechados;
            CONFERIR(v[i - 1].first == 4 && v[i + 1].first == 4 && v[i].second == 60);
        }
    CONFERIR(fechados == 4 || fechados == 5); // a cada segundo, exatamente
    CONFERIR(e.imagem(0) == 1);                // e a boca continuou falando

    // Desligada, só pisca quando pedem; duas vezes seguidas, se for assim.
    Ensaio f(json(R"("piscadaSozinha":false,"piscadaVezes":2)"));
    CONFERIR(filmar(f, 10000, 1).size() == 1);
    f.a.expressoes().piscar();
    v = filmar(f, 1000, 1);
    CONFERIR(std::count_if(v.begin(), v.end(), [](const auto& x) { return x.first == 5; }) == 2);
    CONFERIR(v.back().first == 2);

    // Outra duração estica as imagens na mesma proporção.
    Ensaio g(json(R"("piscadaSozinha":false,"piscadaMs":420)"));
    g.a.expressoes().piscar();
    v = filmar(g, 1000, 1);
    int total = 0;
    for (const auto& [i, t] : v) total += i != 2 ? t : 0;
    CONFERIR(perto(total, 420, 20));

    // Só calado.
    Ensaio h(json(R"("piscadaDe":300,"piscadaAte":600,"piscadaQuando":2)"));
    h.falar(true);
    CONFERIR(filmar(h, 5000, 1).size() == 1);
    h.falar(false);
    CONFERIR(filmar(h, 5000, 1).size() > 10);

    // Os dois olhos, em camadas separadas, fecham juntos mesmo com o tempo sorteado.
    Ensaio d(cena(4, R"("sequencias":[{"imagens":[0]},{"imagens":[1]},{"imagens":[2]},{"imagens":[3]}],
        "camadas":[{"silencio":0,"piscada":1,"piscadaDe":500,"piscadaAte":2000},{"silencio":2,"piscada":3,"piscadaDe":500,"piscadaAte":2000}])"));
    int juntas = 0, separadas = 0;
    for (int i = 0; i < 6000; ++i) {
        d.passar(10);
        const bool a = d.imagem(0) == 1, b = d.imagem(1) == 3;
        juntas += a && b ? 1 : 0;
        separadas += a != b ? 1 : 0;
    }
    CONFERIR(juntas > 200 && separadas == 0);
}

// PNGs do personagem inteiro na boca e nos olhos: um tapa o outro, então aparecem um de cada vez.
void a_piscada_e_a_fala_se_revezam() {
    const auto json = [](const std::string& olhos) {
        return cena(8, R"("sequencias":[{"imagens":[0]},{"imagens":[1]},{"imagens":[2]},{"imagens":[3,4,3],"duracoes":[50,100,50],"saida":1}],
            "camadas":[{"silencio":0,"fala":1},{"piscada":3,"piscadaFalando":3,"piscadaDe":1000,"piscadaAte":1000,"reveza":0,)" + olhos + "}]");
    };
    // O que se vê, de trás para a frente.
    const auto na_tela = [](Ensaio& e) {
        std::vector<int> v;
        for (const auto& i : e.a.quadro().itens) v.push_back(i.a.imagem);
        return v;
    };
    for (const std::string olhos : {R"("silencio":-1)", R"("silencio":2,"cobreAFala":true)"}) {
        const bool abertos = olhos.find("cobre") != std::string::npos;
        const std::vector<int> parada = abertos ? std::vector{2} : std::vector{0};
        Ensaio e(json(olhos));
        int piscadas = 0;
        bool antes = false;
        for (int t = 0; t < 5000; t += 10) {
            e.passar(10);
            const auto v = na_tela(e);
            const bool pisca = v == std::vector{3} || v == std::vector{4};
            CONFERIR(pisca || v == parada); // nunca as duas juntas, e nunca nada
            piscadas += pisca && !antes ? 1 : 0;
            antes = pisca;
        }
        CONFERIR(piscadas >= 3);

        // Falar no meio da piscada traz a boca de volta no mesmo instante.
        e.a.expressoes().piscar();
        e.passar(60);
        CONFERIR(na_tela(e) == std::vector{4});
        e.falar(true);
        e.passar(10);
        CONFERIR(na_tela(e) == std::vector{1});
        // E enquanto a pessoa fala, nada tapa a boca, nem quando pedem para piscar.
        e.a.expressoes().piscar();
        for (int t = 0; t < 5000; t += 10) {
            e.passar(10);
            CONFERIR(na_tela(e) == std::vector{1});
        }
        e.falar(false);
        e.passar(200);
        e.a.expressoes().piscar();
        e.passar(60);
        CONFERIR(na_tela(e) == std::vector{4});
        e.passar(300);
        CONFERIR(na_tela(e) == parada); // acabou sozinha, e a fala voltou
    }

    // Os olhos abertos trazem só os olhos: continuam na tela durante a fala.
    Ensaio e(json(R"("silencio":2)"));
    e.falar(true);
    e.passar(50);
    CONFERIR((na_tela(e) == std::vector{1, 2}));

    // Uma piscada com mistura também troca de uma vez, e leva o corpo separado junto.
    Ensaio g(cena(4, R"("sequencias":[{"imagens":[0]},{"imagens":[1]},{"imagens":[2]},{"imagens":[3],"duracoes":[200],"transicao":150}],
        "camadas":[{"silencio":0},{"silencio":1,"fala":2},{"piscada":3,"piscadaDe":1000,"piscadaAte":1000,"reveza":1,"revezaCorpo":0}])"));
    int trocas = 0;
    for (int t = 0; t < 4000; t += 10) {
        g.passar(10);
        for (const auto& i : g.a.quadro().itens) CONFERIR(i.b.imagem < 0);
        const auto v = na_tela(g);
        CONFERIR(v == std::vector{3} || (v == std::vector{0, 1}));
        trocas += v == std::vector{3} ? 1 : 0;
    }
    CONFERIR(trocas > 20);

    // Uma expressão que só troca a boca também dá a vez à piscada.
    Ensaio h(cena(4, R"("sequencias":[{"imagens":[0]},{"imagens":[1]},{"imagens":[3],"duracoes":[200]}],
        "camadas":[{"silencio":0},{"piscada":2,"piscadaDe":1000,"piscadaAte":1000,"reveza":0}],
        "expressoes":[{"duracao":0,"trocas":[{"camada":0,"silencio":1,"fala":1}]}])"));
    h.a.expressoes().segurar(0, h.agora);
    h.passar(300);
    trocas = 0;
    for (int t = 0; t < 4000; t += 10) {
        h.passar(10);
        const auto v = na_tela(h);
        CONFERIR(v == std::vector{3} || v == std::vector{1});
        trocas += v == std::vector{3} ? 1 : 0;
    }
    CONFERIR(trocas > 20);

    // Se a camada da piscada está escondida, a fala não some por causa dela.
    Ensaio f(json(R"("silencio":2,"cobreAFala":true,"visivel":false)"));
    for (int t = 0; t < 3000; t += 10) {
        f.passar(10);
        CONFERIR(na_tela(f) == std::vector{0});
    }
}

// Uma expressão com esta condição de começar, e outra comum para servir de par.
std::string com_condicao(const std::string& expressao, const std::string& outra = R"({"duracao":500,"saidaMs":0})", const std::string& comandos = "") {
    return cena(4, R"("sequencias":[{"imagens":[0]},{"imagens":[1]},{"imagens":[2,3],"porSegundo":10}],"camadas":[{"silencio":0,"fala":0}],
        "expressoes":[{"saidaMs":0,"trocas":[{"camada":0,"silencio":2,"fala":2}],)" + expressao + "}," + outra + "]" + (comandos.empty() ? "" : ",\"comandos\":[" + comandos + "]"));
}
bool valendo(Ensaio& e, int i = 0) { return e.a.expressoes().situacao(i).valendo; }

void cada_condicao() {
    { // silêncio, há um segundo
        Ensaio e(com_condicao(R"("duracao":300,"comecar":{"tipo":2,"a":1000})"));
        int calado = 0;
        const auto ficar = [&](int ms) {
            for (int t = 0; t < ms; t += 10) {
                e.voz.calado_ms = static_cast<std::uint32_t>(calado += 10);
                e.passar(10);
            }
        };
        ficar(900);
        CONFERIR(!valendo(e));
        ficar(200);
        CONFERIR(valendo(e));
        ficar(5000);
        CONFERIR(!valendo(e)); // continuar calado não repete
    }
    { // uma vogal, também a nasal
        Ensaio e(com_condicao(R"("duracao":0,"enquantoValer":true,"comecar":{"tipo":4,"numero":1})"));
        e.falar(true);
        const auto som = [&](const char* s) {
            std::fill(std::begin(e.voz.som), std::end(e.voz.som), '\0');
            const std::string_view t(s);
            std::copy(t.begin(), t.end(), e.voz.som);
            e.passar(20);
            return valendo(e);
        };
        CONFERIR(!som("e") && som("a") && som("ɐ̃") && !som("s") && !som(""));
    }
    { // o volume, por um tempo
        Ensaio e(com_condicao(R"("duracao":200,"comecar":{"tipo":5,"a":-20,"b":100,"opcao":true})"));
        e.falar(true, -10);
        e.passar(50);
        e.falar(true, -30);
        e.passar(50);
        e.falar(true, -10);
        e.passar(90);
        CONFERIR(!valendo(e));
        e.passar(30);
        CONFERIR(valendo(e));
    }
    { // uma palavra, com a confiança pedida
        Ensaio e(com_condicao(R"("duracao":200,"comecar":{"tipo":6,"numero":7,"a":0.8})"));
        e.palavra(7, 0.6F);
        CONFERIR(!valendo(e));
        e.palavra(8);
        CONFERIR(!valendo(e));
        e.palavra(7);
        CONFERIR(valendo(e));
        e.passar(300);
        CONFERIR(!valendo(e));
        e.palavra(7); // dita outra vez, vale outra vez
        CONFERIR(valendo(e));
    }
    { // de tempo em tempo
        Ensaio e(com_condicao(R"("duracao":100,"comecar":{"tipo":7,"a":1000})"));
        const auto v = filmar(e, 10500);
        const auto n = std::count_if(v.begin(), v.end(), [](const auto& x) { return x.first == 2; });
        CONFERIR(n == 10);
        Ensaio f(com_condicao(R"("duracao":100,"comecar":{"tipo":8,"a":500,"b":1500})"));
        std::set<int> esperas;
        int m = 0;
        for (const auto& [i, t] : filmar(f, 60000)) {
            if (i == 2) ++m;
            else esperas.insert(t);
        }
        CONFERIR(m >= 45 && m <= 75 && esperas.size() > 10);
    }
    { // uma tecla
        Ensaio e(com_condicao(R"("duracao":200,"comecar":{"tipo":9,"numero":112})"));
        e.a.expressoes().tecla(113, e.agora);
        e.passar(10);
        CONFERIR(!valendo(e));
        e.a.expressoes().tecla(112, e.agora);
        e.passar(10);
        CONFERIR(valendo(e));
    }
    { // quando outra começa e quando outra termina
        Ensaio e(com_condicao(R"("duracao":200,"comecar":{"tipo":11,"numero":1})"));
        e.a.expressoes().ativar(1, e.agora);
        e.passar(20);
        CONFERIR(valendo(e) && valendo(e, 1));
        Ensaio f(com_condicao(R"("duracao":200,"comecar":{"tipo":12,"numero":1})"));
        f.a.expressoes().ativar(1, f.agora);
        f.passar(480);
        CONFERIR(!valendo(f) && valendo(f, 1));
        f.passar(50);
        CONFERIR(valendo(f) && !valendo(f, 1));
    }
    // Manual: nunca começa sozinha.
    Ensaio e(com_condicao(R"("duracao":200,"comecar":{"tipo":10})"));
    e.passar(5000);
    CONFERIR(!valendo(e));
}

void juntar_com_e_ou_e_nao() {
    // Palavra E falando alto; a palavra conta por um segundo.
    const std::string alto = R"({"tipo":5,"a":-20,"opcao":true})", palavra = R"({"tipo":6,"numero":7})";
    {
        Ensaio e(com_condicao(R"("duracao":200,"comecar":{"tipo":0,"filhas":[)" + palavra + "," + alto + "]}"));
        e.falar(true, -30);
        e.palavra(7);
        CONFERIR(!valendo(e));
        e.passar(500);
        e.falar(true, -10);
        e.passar(10);
        CONFERIR(valendo(e));
        e.passar(3000);
        CONFERIR(!valendo(e));
        e.falar(true, -30);
        e.palavra(7);
        e.passar(1500); // já esqueceu
        e.falar(true, -10);
        e.passar(20);
        CONFERIR(!valendo(e));
    }
    {
        Ensaio e(com_condicao(R"("duracao":200,"comecar":{"tipo":1,"filhas":[)" + palavra + "," + alto + "]}"));
        e.palavra(7);
        CONFERIR(valendo(e));
        e.passar(500);
        e.falar(true, -10);
        e.passar(10);
        CONFERIR(valendo(e));
        e.passar(500);
        CONFERIR(!valendo(e));
        e.palavra(7); // falar alto já valia, mas a palavra é um acontecimento novo
        CONFERIR(valendo(e));
    }
    { // tecla E NÃO (outra valendo)
        Ensaio e(com_condicao(R"("duracao":200,"comecar":{"tipo":0,"filhas":[{"tipo":9,"numero":5,"memoria":0},{"tipo":13,"numero":1,"negar":true}]})"));
        e.a.expressoes().ativar(1, e.agora);
        e.passar(100);
        e.a.expressoes().tecla(5, e.agora);
        e.passar(10);
        CONFERIR(!valendo(e));
        e.passar(1000);
        e.a.expressoes().tecla(5, e.agora);
        e.passar(10);
        CONFERIR(valendo(e));
    }
}

void como_termina() {
    // Sem duração, vai até a palavra de encerrar.
    Ensaio e(com_condicao(R"("duracao":0,"comecar":{"tipo":6,"numero":1},"terminar":{"tipo":6,"numero":2})"));
    e.palavra(1);
    e.passar(5000);
    CONFERIR(valendo(e));
    e.palavra(2);
    CONFERIR(!valendo(e));
    // Enquanto falar.
    Ensaio f(com_condicao(R"("duracao":500,"enquantoValer":true,"comecar":{"tipo":3})"));
    f.falar(true);
    f.passar(3000);
    CONFERIR(valendo(f));
    f.falar(false);
    f.passar(20);
    CONFERIR(!valendo(f));
    f.a.expressoes().ativar(0, f.agora); // chamada à mão, não depende da condição
    f.passar(100);
    CONFERIR(valendo(f));
}

void quando_ja_esta_tocando() {
    const auto contar = [](int se_ja) { // chama aos 0 e aos 150 ms, com duração de 300 e duas imagens de 100
        Ensaio e(com_condicao(R"("duracao":300,"seJa":)" + std::to_string(se_ja)));
        auto& x = e.a.expressoes();
        x.ativar(0, e.agora);
        auto v = filmar(e, 150);
        x.ativar(0, e.agora);
        const auto w = filmar(e, 1500);
        int fica = 0;
        for (const auto& [i, t] : w) fica += i != 0 ? t : 0;
        return std::pair{fica + 150, w[0]};
    };
    CONFERIR(perto(contar(0).first, 450, 20)); // renova o tempo
    CONFERIR(perto(contar(1).first, 300, 20)); // ignora
    const auto [total, primeira] = contar(2);     // recomeça da primeira imagem
    CONFERIR(perto(total, 450, 20) && primeira.first == 2 && primeira.second >= 90);
    CONFERIR(contar(0).second.first == 3);
    CONFERIR(perto(contar(3).first, 600, 20)); // espera a vez

    // A fila tem limite, e cancelar esvazia.
    Ensaio e(com_condicao(R"("duracao":300,"seJa":3)"));
    for (int i = 0; i < 50; ++i) e.a.expressoes().ativar(0, e.agora);
    CONFERIR(e.a.expressoes().situacao(0).na_fila == 8);
    e.a.expressoes().cancelar(0, e.agora);
    e.passar(20);
    CONFERIR(!valendo(e));
}

void o_botao_troca_e_segura() {
    Ensaio e(com_condicao(R"("duracao":300,"terminar":{"tipo":9,"numero":5})", R"({"duracao":300,"saidaMs":0})"));
    auto& x = e.a.expressoes();
    const auto do_botao = [&](int i) { return x.situacao(i).do_botao; };
    x.trocar(0, e.agora);
    e.passar(5000); // fica além da duração
    CONFERIR(valendo(e) && do_botao(0));
    x.trocar(1, e.agora); // o outro botão toma o lugar
    e.passar(20);
    CONFERIR(!valendo(e) && valendo(e, 1) && do_botao(1));
    x.trocar(1, e.agora); // de novo, desliga
    e.passar(20);
    CONFERIR(!valendo(e, 1) && x.principal() == -1);

    // A voz mostra outra por um tempo, e a do botão volta.
    x.trocar(0, e.agora);
    e.passar(100);
    x.ativar(1, e.agora);
    e.passar(20);
    CONFERIR(x.principal() == 1);
    e.passar(1000);
    CONFERIR(x.principal() == 0 && valendo(e));
    x.ativar(0, e.agora); // a voz chamar a mesma não põe prazo nela
    e.passar(1000);
    CONFERIR(valendo(e));
    x.tecla(5, e.agora); // nem a condição de terminar a tira
    e.passar(20);
    CONFERIR(valendo(e));
    x.cancelar_tudo(e.agora);
    e.passar(20);
    CONFERIR(!valendo(e));

    // O botão toma para si a que a voz já tinha chamado, e a põe na frente.
    x.ativar(0, e.agora);
    x.ativar(1, e.agora);
    x.trocar(0, e.agora);
    CONFERIR(x.principal() == 0);
    e.passar(2000);
    CONFERIR(valendo(e) && do_botao(0) && !valendo(e, 1));
    x.trocar(-1, e.agora);
    x.trocar(99, e.agora);
    e.passar(20);
    CONFERIR(!valendo(e) && x.principal() == -1);
}

void nada_se_repete_sem_querer() {
    // Duas que se chamam uma à outra não podem travar nem disparar centenas de vezes.
    Ensaio e(com_condicao(R"("duracao":10,"comecar":{"tipo":1,"filhas":[{"tipo":12,"numero":1},{"tipo":9,"numero":1}]})", R"({"duracao":10,"saidaMs":0,"comecar":{"tipo":12,"numero":0}})"));
    e.a.expressoes().tecla(1, e.agora);
    int comecos = 0;
    for (bool antes = false; e.agora < 10000;) {
        e.passar(10);
        comecos += valendo(e) && !antes ? 1 : 0;
        antes = valendo(e);
    }
    CONFERIR(comecos >= 1 && comecos <= 100);
    // O intervalo mínimo segura a palavra dita muitas vezes.
    Ensaio f(com_condicao(R"("duracao":100,"intervalo":2000,"comecar":{"tipo":6,"numero":1})"));
    int vezes = 0;
    for (int i = 0; i < 20; ++i) {
        f.palavra(1);
        vezes += valendo(f) ? 1 : 0;
        f.passar(190);
    }
    CONFERIR(vezes == 2 && f.a.expressoes().cedo_demais == 18);
}

void enquanto_a_condicao_vale() {
    // Calou de novo antes de acabar o descanso: começa quando ele acaba, e não só na próxima vez.
    Ensaio e(com_condicao(R"("duracao":0,"saidaMs":0,"enquantoValer":true,"intervalo":2000,"comecar":{"tipo":2,"a":0})"));
    e.passar(500);
    CONFERIR(valendo(e));
    e.falar(true);
    e.passar(300);
    CONFERIR(!valendo(e));
    e.falar(false);
    e.passar(500);
    CONFERIR(!valendo(e) && e.a.expressoes().cedo_demais == 1);
    e.passar(1000);
    CONFERIR(valendo(e));
    // Chamada antes por uma palavra, também termina quando a condição deixa de valer.
    Ensaio f(com_condicao(R"("duracao":5000,"saidaMs":0,"enquantoValer":true,"comecar":{"tipo":2,"a":0})"));
    f.falar(true);
    f.passar(50);
    f.a.expressoes().ativar(0, f.agora);
    f.passar(50);
    f.falar(false);
    f.passar(100);
    CONFERIR(valendo(f));
    f.falar(true);
    f.passar(100);
    CONFERIR(!valendo(f));
}

void um_tempo_menor_vale_logo() {
    const auto json = [](int ms) { return com_condicao(R"("duracao":300,"saidaMs":0,"comecar":{"tipo":7,"a":)" + std::to_string(ms) + "}"); };
    Ensaio e(json(600'000));
    e.passar(100);
    e.a.trocar_cena(Cena::ler(json(1000)));
    int vezes = 0;
    for (int i = 0; i < 30; ++i) {
        e.passar(100);
        vezes += valendo(e) ? 1 : 0;
    }
    CONFERIR(vezes >= 1);
}

void o_comando_manda_mais() {
    const auto json = com_condicao(R"("duracao":100,"prioridade":1)", R"({"duracao":100,"prioridade":5,"saidaMs":0,"trocas":[{"camada":0,"silencio":1,"fala":1}]})",
        R"({"palavras":[1],"intervalo":0,"expressoes":[0,1]},{"palavras":[2],"intervalo":0,"expressoes":[0],"duracao":1000,"prioridade":9},
           {"palavras":[3],"intervalo":0,"expressoes":[0],"condicao":{"tipo":3}},{"palavras":[4],"intervalo":0,"acao":3})");
    Ensaio e(json);
    e.palavra(1); // as duas juntas; a de maior prioridade aparece
    CONFERIR(valendo(e, 0) && valendo(e, 1) && e.imagem() == 1);
    e.passar(200);
    e.a.expressoes().ativar(1, e.agora);
    e.palavra(2); // com a prioridade e a duração do comando
    CONFERIR(e.imagem() == 2);
    e.passar(800);
    CONFERIR(valendo(e, 0) && !valendo(e, 1));
    e.passar(300);
    e.palavra(3);
    CONFERIR(!valendo(e, 0) && e.a.expressoes().sem_condicao == 1);
    e.falar(true);
    e.passar(10);
    e.palavra(3);
    CONFERIR(valendo(e, 0));
}

// Um personagem com mais imagens do que o limite de memória.
void le_as_imagens_aos_poucos() {
    const teste::Pasta pasta;
    constexpr int quantas = 60, lado = 1000; // 4 MB cada uma, 240 MB ao todo
    std::string imagens_, todas;
    for (int i = 0; i < quantas; ++i) {
        const auto cor = 0xFF000000U | static_cast<std::uint32_t>(i * 4) << 16U;
        const auto a = pasta.salvar(("q" + std::to_string(i) + ".png").c_str(), teste::png(lado, lado, [&](int, int) { return cor; }));
        imagens_ += (i > 0 ? "," : "") + std::string(R"({"arquivo":")") + a + R"(","largura":1000,"altura":1000})";
        todas += (i > 0 ? "," : "") + std::to_string(i);
    }
    const auto cena = [&](int por_segundo) {
        return R"({"largura":1000,"altura":1000,"imagens":[)" + imagens_ + R"(],"sequencias":[{"imagens":[)" + todas + R"(],"porSegundo":)" + std::to_string(por_segundo) + R"(}],"camadas":[{"silencio":0}]})";
    };
    const auto json = cena(20);
    Modulo m(0, [](bool) -> std::unique_ptr<Desenhista> { return nullptr; });
    vp_carga c{};
    CONFERIR(m.definir_desenho({0, 0, 30, VP_MODO_CPU, 64, 0, 0}) == VP_OK);
    const auto antes = std::chrono::steady_clock::now();
    CONFERIR(m.carregar(json, c) == VP_OK);
    const auto cada = std::chrono::duration<double>(std::chrono::steady_clock::now() - antes).count() / std::max(1U, c.lidas);
    CONFERIR(c.falhas == 0 && c.usadas == quantas && c.adiadas > 30 && c.lidas + c.adiadas == quantas && c.bytes < (80U << 20U));
    m.pedir_previa(16, 16);
    std::set<std::uint32_t> cores;
    std::vector<std::uint8_t> p(16 * 16 * 4);
    std::uint32_t w = 0, h = 0;
    std::uint64_t n = 0;
    for (int i = 0; i < 2 * quantas; ++i) { // duas voltas
        m.avancar(50);
        if (m.ler_previa(p, w, h, n) == VP_OK) cores.insert(static_cast<std::uint32_t>(p[8 * 16 * 4 + 32 + 2]));
    }
    CONFERIR(cores.size() == quantas); // todas apareceram, cada uma na sua vez

    // Com thread própria, as próximas chegam antes da hora. O ritmo cabe na máquina: com a
    // conferência de memória ligada, ler uma imagem demora muito mais que o normal.
    const int ritmo = std::clamp(static_cast<int>(0.25 / cada), 1, 20);
    Modulo v(30, [](bool) -> std::unique_ptr<Desenhista> { return nullptr; });
    CONFERIR(v.definir_desenho({0, 0, 30, VP_MODO_CPU, 64, 0, 0}) == VP_OK && v.carregar(cena(ritmo), c) == VP_OK);
    v.pedir_previa(16, 16);
    cores.clear();
    const auto ate = std::chrono::steady_clock::now() + std::chrono::seconds(20 + 2 * quantas / ritmo);
    const auto comeco = std::chrono::steady_clock::now();
    while (cores.size() < quantas && std::chrono::steady_clock::now() < ate) {
        if (v.ler_previa(p, w, h, n) == VP_OK) cores.insert(static_cast<std::uint32_t>(p[8 * 16 * 4 + 32 + 2]));
        std::this_thread::sleep_for(std::chrono::milliseconds(5));
    }
    std::printf("imagens lidas na hora: %zu de %d apareceram em %.1f s, a %d por segundo\n", cores.size(), quantas,
                std::chrono::duration<double>(std::chrono::steady_clock::now() - comeco).count(), ritmo);
    CONFERIR(cores.size() == quantas);
}

} // namespace

void testes_condicoes() {
    cada_imagem_tem_seu_tempo();
    entrada_meio_e_saida();
    a_boca_nao_espera_a_passagem();
    a_piscada_nao_depende_da_fala();
    a_piscada_e_a_fala_se_revezam();
    cada_condicao();
    juntar_com_e_ou_e_nao();
    como_termina();
    quando_ja_esta_tocando();
    o_botao_troca_e_segura();
    nada_se_repete_sem_querer();
    enquanto_a_condicao_vale();
    um_tempo_menor_vale_logo();
    o_comando_manda_mais();
    le_as_imagens_aos_poucos();
}
