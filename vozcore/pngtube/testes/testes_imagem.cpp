#include "acervo.hpp"
#include "conferir.hpp"
#include "json.hpp"
#include "png.hpp"

using namespace pngtube;

namespace {

void so_abre_png_inteiro(const teste::Pasta& pasta) {
    const auto bom = teste::png(40, 30, [](int x, int y) { return x >= 10 && x < 20 && y >= 5 && y < 25 ? 0x80FF0000U : 0U; });
    Exame e;
    CONFERIR(examinar(pasta.salvar("bom.png", bom), e) == Falha::nenhuma);
    CONFERIR(e.largura == 40 && e.altura == 30 && e.tem_transparencia && !e.vazia);
    CONFERIR(e.x == 10 && e.y == 5 && e.w == 10 && e.h == 20);
    CONFERIR(examinar(pasta.salvar("vazio.png", teste::png(8, 8, [](int, int) { return 0U; })), e) == Falha::nenhuma && e.vazia);
    CONFERIR(examinar(pasta.salvar("opaco.png", teste::png(1, 1, [](int, int) { return 0xFF123456U; })), e) == Falha::nenhuma && !e.tem_transparencia);

    CONFERIR(examinar("nao-existe.png", e) == Falha::nao_abre);
    CONFERIR(examinar(pasta.salvar("texto.png", {'o', 'i'}), e) == Falha::nao_e_png);
    CONFERIR(examinar(pasta.salvar("nada.png", {}), e) == Falha::nao_e_png);
    CONFERIR(examinar(pasta.salvar("jpeg.png", {0xFF, 0xD8, 0xFF, 0xE0, 0, 16, 'J', 'F', 'I', 'F'}), e) == Falha::nao_e_png);

    // Cortado em qualquer ponto, não passa e não derruba.
    int w = 0, h = 0;
    for (std::size_t n = 0; n < bom.size(); ++n) CONFERIR(conferir_png(std::span(bom).first(n), w, h) != Falha::nenhuma);
    // Um byte trocado em qualquer lugar, também não.
    int passaram = 0;
    for (std::size_t n = 0; n < bom.size(); n += 7) {
        auto ruim = bom;
        ruim[n] ^= 0x10;
        passaram += conferir_png(ruim, w, h) == Falha::nenhuma ? 1 : 0;
    }
    CONFERIR(passaram == 0);

    // As somas batem, mas os pontos não chegam para o tamanho declarado.
    std::vector<std::uint8_t> mentira{0x89, 'P', 'N', 'G', '\r', '\n', 0x1A, '\n'}, ihdr;
    teste::inteiro(ihdr, 4000);
    teste::inteiro(ihdr, 4000);
    for (const int v : {8, 6, 0, 0, 0}) ihdr.push_back(static_cast<std::uint8_t>(v));
    teste::bloco(mentira, "IHDR", ihdr);
    teste::bloco(mentira, "IDAT", {0x78, 0x01, 1, 0, 0, 0xFF, 0xFF, 0, 0, 0, 1});
    teste::bloco(mentira, "IEND", {});
    CONFERIR(conferir_png(mentira, w, h) == Falha::nenhuma);
    // O leitor do Windows entrega os pontos que faltam como transparentes; o editor recusa a imagem por estar vazia.
    e = {};
    const auto f = examinar(pasta.salvar("mentira.png", mentira), e);
    CONFERIR(f == Falha::danificada || (f == Falha::nenhuma && e.vazia));

    // Uma "bomba": poucos bytes que pedem gigabytes.
    for (const std::uint32_t lado : {8193U, 60000U, 0x7FFFFFFFU, 0xFFFFFFFFU}) {
        std::vector<std::uint8_t> bomba{0x89, 'P', 'N', 'G', '\r', '\n', 0x1A, '\n'}, i;
        teste::inteiro(i, lado);
        teste::inteiro(i, lado);
        for (const int v : {8, 6, 0, 0, 0}) i.push_back(static_cast<std::uint8_t>(v));
        teste::bloco(bomba, "IHDR", i);
        teste::bloco(bomba, "IEND", {});
        CONFERIR(conferir_png(bomba, w, h) == Falha::grande_demais);
    }
}

void prepara_para_desenhar(const teste::Pasta& pasta) {
    Figura f;
    f.origem.arquivo = pasta.salvar("meio.png", teste::png(64, 64, [](int x, int y) { return x >= 16 && x < 48 && y >= 32 ? 0x80FF8000U : 0U; }));
    f.origem.largura = f.origem.altura = 64;
    CONFERIR(preparar(f) == Falha::nenhuma);
    CONFERIR(f.largura == 34 && f.altura == 34);         // só o que aparece, com a borda
    CONFERIR(f.pontos.linha(0)[5] == 0);
    CONFERIR(f.pontos.linha(1)[1] == 0x80804000U);       // a cor vem multiplicada pelo alfa
    const auto p = f.ajuste(1, 1);
    CONFERIR(p.x == 16 && p.y == 32);                    // e volta para o lugar de antes
    f.reducao = 4;
    CONFERIR(preparar(f) == Falha::nenhuma);
    CONFERIR(f.largura == 10 && f.altura == 10 && f.pontos.linha(4)[4] == 0x80804000U);
    CONFERIR(f.ajuste(1, 1).x == 16 && f.ajuste(9, 9).x == 48);

    // Um fundo verde vira transparência, e o personagem fica.
    Figura v;
    v.origem.arquivo = pasta.salvar("verde.png", teste::png(20, 20, [](int x, int) { return x < 10 ? 0xFF00FF00U : 0xFFCC2244U; }));
    v.origem.largura = v.origem.altura = 20;
    v.origem.tirar_cor = true;
    v.origem.cor = {0, 255, 0};
    v.origem.tolerancia = 0.1F;
    CONFERIR(preparar(v) == Falha::nenhuma && v.largura == 12 && v.pontos.linha(3)[3] == 0xFFCC2244U);
}

std::string cena_com(const std::string& a, const std::string& b, int escala = 1) {
    return R"({"largura":100,"altura":100,"imagens":[{"arquivo":")" + a + R"(","largura":100,"altura":100,"escala":)" + std::to_string(escala) + R"(},
        {"arquivo":")" + b + R"(","largura":100,"altura":100}],"sequencias":[{"imagens":[0]},{"imagens":[1]}],
        "camadas":[{"silencio":0,"fala":1}]})";
}

void guarda_o_que_ja_leu(const teste::Pasta& pasta) {
    const auto quadrado = [](std::uint32_t c) { return teste::png(100, 100, [c](int, int) { return c; }); };
    const auto a = pasta.salvar("a.png", quadrado(0xFFFF0000U));
    const auto b = pasta.salvar("b.png", quadrado(0xFF0000FFU));
    Acervo acervo(1U << 20U);
    Carga c;
    const auto f = acervo.carregar(*Cena::ler(cena_com(a, b)), 1, c);
    CONFERIR(c.usadas == 2 && c.lidas == 2 && c.falhas.empty() && f.size() == 2 && f[0] && f[1]);
    c = {};
    const auto g = acervo.carregar(*Cena::ler(cena_com(a, b)), 1, c);
    CONFERIR(c.lidas == 0 && g[0] == f[0]);
    c = {};
    const auto h = acervo.carregar(*Cena::ler(cena_com(a, "nao-existe/sumiu.png")), 1, c);
    CONFERIR(c.falhas.size() == 1 && c.falhas[0] == std::pair(1, Falha::nao_abre) && h[0] && !h[1]);
    // Uma camada desenhada atrás do próprio pai: a imagem dela é usada do mesmo jeito.
    auto atras = cena_com(a, b);
    atras.replace(atras.find("\"camadas\""), std::string::npos, R"("camadas":[{"silencio":0,"pai":1},{"silencio":1}]})");
    c = {};
    const auto i = acervo.carregar(*Cena::ler(atras), 1, c);
    CONFERIR(c.usadas == 2 && i[0] && i[1]);
}

void o_json_aguenta_qualquer_coisa() {
    // Fora da macro: o MSVC de 2022 estranha estes códigos dentro dela.
    const std::string_view com_tudo = R"({"a":[1,2.5,-3e2],"b":"á\u00e7\ud83d\ude00\n","c":true,"d":null})";
    CONFERIR(Json::ler(com_tudo).has_value());
    const auto j = Json::ler(R"({"a":[1,2.5,-3e2],"b":"\u00e7\ud83d\ude00"})");
    CONFERIR(j && (*j)["a"].lista().size() == 3 && (*j)["a"].lista()[2].numero(0, -1000, 1000) == -300);
    CONFERIR(j && (*j)["b"].texto() == "ç😀" && (*j)["nada"].inteiro(7, 0, 10) == 7);
    for (const char* ruim : {"", "{", "[1,", "{\"a\"}", "{\"a\":1,}", "nul", "\"\\u12\"", "\"\\ud800\"", "1 2", "[1e999999]x", "{\"a\":tru}"})
        CONFERIR(!Json::ler(ruim).has_value());
    CONFERIR(!Json::ler(std::string(100'000, '[')).has_value()); // sem estourar a pilha
    for (const char* ruim : {"[]", "{}", R"({"largura":0,"altura":5})", R"({"largura":9,"altura":9,"sequencias":[{"imagens":[0]}]})",
                             R"({"largura":9,"altura":9,"camadas":[{"pai":0}]})", R"({"largura":9,"altura":9,"camadas":[{"mascara":4}]})",
                             R"({"largura":9,"altura":9,"comandos":[{"gatilho":0}]})", R"({"largura":9,"altura":9,"expressoes":[{"trocas":[{"camada":0}]}]})"})
        CONFERIR(Cena::ler(ruim) == nullptr);
    CONFERIR(Cena::ler(R"({"largura":9,"altura":9})") != nullptr);
}

} // namespace

void testes_imagem() {
    const teste::Pasta pasta;
    so_abre_png_inteiro(pasta);
    prepara_para_desenhar(pasta);
    guarda_o_que_ja_leu(pasta);
    o_json_aguenta_qualquer_coisa();
}
