// Personagens, imagens e eventos estragados de propósito, sorteados com semente fixa. O que
// se confere é que nada trava, estoura a memória ou sai do lugar; por isso valem mais com o
// ASan e o UBSan ligados.
//   testes_invasao_pngtube [rodadas] [semente]
#include "conferir.hpp"
#include "png.hpp"
#include "vozcore/pngtube.h"

#include <cstdlib>
#include <cstring>
#include <iterator>
#include <limits>
#include <random>

namespace {

std::mt19937 sorte;

std::size_t ate(std::size_t n) { return n == 0 ? 0 : sorte() % n; }

float numero_estranho() {
    constexpr float estranhos[] = {0, -0.0F, 1, -1, 1e-40F, 1e5F, -1e5F, 3e38F, -3e38F, std::numeric_limits<float>::infinity(),
                                   -std::numeric_limits<float>::infinity(), std::numeric_limits<float>::quiet_NaN()};
    if (ate(3) == 0) return estranhos[ate(std::size(estranhos))];
    return std::uniform_real_distribution<float>(-200, 200)(sorte);
}

std::string valor() {
    static const char* const soltos[] = {"0", "1", "-1", "2", "0.5", "1e30", "-1e30", "1e-30", "99999999999999999999", "100000", "-100000", "true", "false", "null", "\"\"", "[]", "{}", "[0,1,2]"};
    if (ate(2) == 0) return std::to_string(static_cast<int>(ate(5)) - 1);
    if (ate(2) == 0) return std::to_string(std::uniform_real_distribution<double>(-500, 5000)(sorte));
    return soltos[ate(std::size(soltos))];
}

std::string objeto(std::initializer_list<const char*> campos, const std::string& fixo = "") {
    std::string s = "{" + fixo;
    bool primeiro = fixo.empty();
    for (const char* c : campos) {
        if (ate(3) == 0) continue;
        if (!primeiro) s += ',';
        primeiro = false;
        s += '"' + std::string(c) + "\":" + valor();
    }
    return s + "}";
}

// Uma posição que quase sempre existe, para o personagem ser aceito.
std::string qual(std::size_t quantas) { return std::to_string(ate(60) == 0 ? static_cast<int>(ate(3000)) : static_cast<int>(ate(quantas + 1)) - 1); }

template <typename F>
std::string lista(std::size_t n, F&& um) {
    std::string s = "[";
    for (std::size_t i = 0; i < n; ++i) s += (i > 0 ? "," : "") + um(i);
    return s + "]";
}

std::string condicao(std::size_t expressoes, int fundo = 0) {
    if (ate(4) == 0) return valor();
    return objeto({"negar", "a", "b", "opcao", "memoria"}, "\"tipo\":" + std::to_string(static_cast<int>(ate(ate(30) == 0 ? 20 : expressoes > 0 ? 14 : 11))) + ",\"numero\":" + std::to_string(ate(expressoes > 0 ? expressoes : 4)) +
                  ",\"filhas\":" + lista(ate(ate(50) == 0 ? 8 : fundo > 1 ? 1 : 3), [&](std::size_t) { return condicao(expressoes, fundo + 1); }));
}

std::string personagem(const std::vector<std::string>& arquivos) {
    const std::size_t sequencias = 1 + ate(4), camadas = 1 + ate(6), expressoes = ate(4);
    const auto movimentos = [&](bool com_camada) {
        return lista(ate(4), [&](std::size_t) {
            return objeto({"gesto", "quando", "amplitude", "periodo", "vozNaAmplitude", "vozNaVelocidade", "curva"}, com_camada ? "\"camada\":" + std::to_string(ate(camadas)) : "\"gesto\":" + std::to_string(ate(7)));
        });
    };
    std::string j = "{\"largura\":" + std::to_string(1 + ate(ate(10) == 0 ? 9000 : 120)) + ",\"altura\":" + std::to_string(1 + ate(120));
    j += ",\"imagens\":" + lista(arquivos.size(), [&](std::size_t i) {
        return objeto({"alinharX", "alinharY", "x", "y", "escala", "rotacao", "espelhar", "tirarCor", "tolerancia"}, "\"arquivo\":\"" + arquivos[i] + "\",\"largura\":" + std::to_string(1 + ate(80)) + ",\"altura\":" + std::to_string(1 + ate(80)));
    });
    j += ",\"sequencias\":" + lista(sequencias, [&](std::size_t) {
        return objeto({"porSegundo", "modo", "vozNaVelocidade", "transicao", "curva", "duracoes", "vezes", "inverso", "entrada", "saida"}, (ate(3) == 0 ? "\"duracoes\":[1,0,-5,1e9]," : std::string()) + "\"imagens\":" + lista(ate(ate(8) == 0 ? 40 : 5), [&](std::size_t) { return std::to_string(ate(arquivos.size())); }));
    });
    j += ",\"camadas\":" + lista(camadas, [&](std::size_t i) {
        const auto outra = [&] { return ate(3) == 0 && i > 0 ? std::to_string(ate(i)) : std::string("-1"); };
        return objeto({"visivel", "opacidade", "x", "y", "escala", "rotacao", "origemX", "origemY", "vinculoForca", "vinculoAtraso", "piscadaDe", "piscadaAte", "piscadaSozinha", "piscadaVezes", "piscadaMs", "piscadaQuando", "reveza", "cobreAFala"},
                      "\"pai\":" + (ate(40) == 0 ? qual(camadas) : outra()) + ",\"mascara\":" + outra() + ",\"vinculo\":" + outra() + ",\"silencio\":" + qual(sequencias) + ",\"fala\":" + qual(sequencias) +
                          ",\"piscada\":" + qual(sequencias) + ",\"piscadaFalando\":" + qual(sequencias) + ",\"boca\":" + lista(ate(16), [&](std::size_t) { return qual(sequencias); }) + ",\"movimentos\":" + movimentos(false));
    });
    j += ",\"expressoes\":" + lista(expressoes, [&](std::size_t) {
        return objeto({"prioridade", "duracao", "entradaMs", "saidaMs", "entrada", "saida", "cor", "corForca", "seJa", "enquantoValer", "intervalo"},
                      "\"comecar\":" + condicao(expressoes) + ",\"terminar\":" + condicao(expressoes) + ",\"trocas\":" + lista(ate(3), [&](std::size_t) { return "{\"camada\":" + std::to_string(ate(camadas)) + ",\"silencio\":" + qual(sequencias) + ",\"fala\":" + qual(sequencias) + "}"; }) + ",\"movimentos\":" + movimentos(true));
    });
    j += ",\"comandos\":" + lista(ate(4), [&](std::size_t) {
        return objeto({"gatilho", "janela", "confianca", "sozinha", "limite", "acima", "durante", "intervalo", "acao", "duracao", "prioridade"},
                      "\"condicao\":" + condicao(expressoes) + ",\"palavras\":" + lista(1 + ate(3), [&](std::size_t) { return std::to_string(ate(4)); }) + ",\"expressoes\":" + lista(expressoes > 0 ? ate(3) : 0, [&](std::size_t) { return std::to_string(ate(expressoes)); }));
    });
    j += ",\"boca\":" + objeto({"fonemas", "confianca", "volumeMinimo", "estabilidade", "duracaoMinima", "transicao"}, R"("sons":[{"som":"a","visema":1},{"som":"m","visema":7}])");
    return j + "}";
}

void personagens_estragados(int rodadas, const teste::Pasta& pasta) {
    std::vector<std::string> arquivos;
    for (int i = 0; i < 4; ++i)
        arquivos.push_back(pasta.salvar(("i" + std::to_string(i) + ".png").c_str(), teste::png(9 + i * 17, 40 - i * 9, [&](int x, int y) { return static_cast<std::uint32_t>(x * 7 + y * 3) << 24U | 0x3080C0U; })));
    vp_modulo* m = nullptr;
    CONFERIR(vp_criar(0, &m) == VP_OK);
    std::vector<std::uint8_t> previa(64U * 64U * 4U);
    int aceitos = 0;
    for (int r = 0; r < rodadas; ++r) {
        auto j = personagem(arquivos);
        // Parte dos arquivos nem JSON é mais.
        if (ate(5) == 0) {
            for (std::size_t n = 1 + ate(4); n > 0; --n) j[ate(j.size())] = "{}[]\",:\\0e-u\xC3"[ate(14)];
            if (ate(3) == 0) j.resize(ate(j.size()));
        }
        vp_carga c{};
        const auto status = vp_carregar(m, j.data(), static_cast<std::uint32_t>(j.size()), &c);
        CONFERIR(status == VP_OK || status == VP_CENA_INVALIDA);
        aceitos += status == VP_OK ? 1 : 0;
        const vp_desenho d{static_cast<std::uint32_t>(ate(3) == 0 ? 0 : 1 + ate(200)), static_cast<std::uint32_t>(ate(3) == 0 ? 0 : 1 + ate(200)), static_cast<std::uint32_t>(ate(70)), VP_MODO_CPU, static_cast<std::uint32_t>(ate(3)),
                           static_cast<std::uint32_t>(ate(3) == 0 ? 0 : 1 + ate(200)), static_cast<std::uint32_t>(ate(3) == 0 ? 0 : 1 + ate(200))};
        vp_definir_desenho(m, &d);
        vp_pedir_previa(m, 1 + static_cast<std::uint32_t>(ate(64)), 1 + static_cast<std::uint32_t>(ate(64)));
        for (int passo = 0; passo < 12; ++passo) {
            vp_evento e[8];
            for (auto& x : e) {
                std::memset(&x, 0, sizeof x);
                x.tipo = static_cast<std::uint32_t>(ate(12) == 0 ? sorte() : 1 + ate(3));
                x.palavra = static_cast<std::uint32_t>(ate(5));
                x.volume_dbfs = numero_estranho();
                x.frequencia_hz = numero_estranho();
                x.inclinacao_st_s = numero_estranho();
                x.entonacao = static_cast<std::uint32_t>(ate(6));
                x.voz = static_cast<std::uint32_t>(ate(2));
                x.silencio = static_cast<std::uint32_t>(ate(2));
                x.confianca = ate(3) == 0 ? numero_estranho() : 0.9F;
                for (auto& s : x.som) s = ate(6) == 0 ? static_cast<char>(sorte()) : "am\0"[ate(3)]; // pode vir sem o zero do fim
            }
            CONFERIR(vp_publicar(m, e, static_cast<std::uint32_t>(ate(9))) != VP_ERRO_DO_SISTEMA);
            vp_executar_comando(m, static_cast<std::uint32_t>(ate(6)));
            vp_segurar_expressao(m, static_cast<std::int32_t>(ate(8)) - 2);
            vp_ativar_expressao(m, static_cast<std::uint32_t>(ate(6)));
            if (ate(3) == 0) vp_trocar_expressao(m, static_cast<std::int32_t>(ate(8)) - 2);
            vp_apertar_tecla(m, static_cast<std::uint32_t>(ate(4)));
            if (ate(6) == 0) vp_piscar(m);
            if (ate(4) == 0) vp_cancelar_expressao(m, static_cast<std::int32_t>(ate(6)) - 1);
            CONFERIR(vp_avancar(m, static_cast<std::uint32_t>(ate(20) == 0 ? sorte() : ate(120))) == VP_OK);
            std::uint32_t marcas[2], quantas = 2;
            CONFERIR(vp_ler_expressoes(m, marcas, &quantas) == VP_OK);
            std::uint32_t w = 0, h = 0;
            std::uint64_t n = 0;
            vp_ler_previa(m, previa.data(), static_cast<std::uint32_t>(previa.size()), &w, &h, &n);
        }
        vp_estado s{};
        CONFERIR(vp_ler_estado(m, &s) == VP_OK && s.visema < 13);
    }
    vp_estado s{};
    vp_ler_estado(m, &s);
    vp_destruir(m);
    CONFERIR(s.desenhados > static_cast<std::uint64_t>(rodadas));
    CONFERIR(aceitos > rodadas / 4); // senão, só a porta de entrada foi testada
    std::printf("%d personagens sorteados, %d aceitos, %llu desenhos\n", rodadas, aceitos, static_cast<unsigned long long>(s.desenhados));
}

void imagens_estragadas(int rodadas, const teste::Pasta& pasta) {
    const auto boa = teste::png(40, 30, [](int x, int y) { return static_cast<std::uint32_t>(x * 6) << 24U | static_cast<std::uint32_t>(y * 900); });
    int abertas = 0;
    for (int r = 0; r < rodadas; ++r) {
        auto b = boa;
        if (ate(2) == 0) {
            // Refaz os blocos com as somas certas, para o estrago chegar até quem descomprime.
            std::vector<std::uint8_t> ihdr(boa.begin() + 16, boa.begin() + 29), idat(boa.begin() + 41, boa.end() - 16);
            for (std::size_t n = ate(3); n > 0; --n) ihdr[ate(ihdr.size())] = static_cast<std::uint8_t>(ate(2) == 0 ? ate(20) : sorte());
            for (std::size_t n = ate(4); n > 0; --n) idat[ate(ate(2) == 0 ? 8 : idat.size())] = static_cast<std::uint8_t>(sorte());
            if (ate(4) == 0) idat.resize(ate(idat.size()));
            b.assign(boa.begin(), boa.begin() + 8);
            teste::bloco(b, "IHDR", ihdr);
            static const char* const outros[] = {"PLTE", "tRNS", "gAMA", "iCCP", "acTL", "IHDR", "zzzz"};
            if (ate(3) == 0) {
                std::vector<std::uint8_t> lixo(ate(900));
                for (auto& x : lixo) x = static_cast<std::uint8_t>(sorte());
                teste::bloco(b, outros[ate(std::size(outros))], lixo);
            }
            teste::bloco(b, "IDAT", idat);
            teste::bloco(b, "IEND", {});
        } else {
            for (std::size_t n = 1 + ate(4); n > 0; --n) b[ate(b.size())] = static_cast<std::uint8_t>(sorte());
            if (ate(3) == 0) b.resize(ate(b.size()));
        }
        vp_imagem i{};
        const auto status = vp_examinar_imagem(pasta.salvar("ruim.png", b).c_str(), &i);
        CONFERIR(status == VP_OK || status == VP_NAO_E_PNG || status == VP_GRANDE_DEMAIS || status == VP_DANIFICADA);
        if (status != VP_OK) continue;
        ++abertas;
        CONFERIR(i.largura > 0 && i.largura <= 8192 && i.altura > 0 && i.altura <= 8192 && i.x + i.w <= i.largura && i.y + i.h <= i.altura);
    }
    std::printf("%d imagens estragadas, %d ainda abrem\n", rodadas, abertas);
}

} // namespace

int main(int argc, char** argv) {
    const int rodadas = argc > 1 ? std::atoi(argv[1]) : 300;
    sorte.seed(argc > 2 ? static_cast<unsigned>(std::atoi(argv[2])) : 1U);
    const teste::Pasta pasta(" invasao " + std::to_string(argc > 2 ? std::atoi(argv[2]) : 1));
    personagens_estragados(rodadas, pasta);
    imagens_estragadas(rodadas * 2, pasta);
    std::printf(falhas == 0 ? "Invasão: nada travou nem saiu do lugar\n" : "Invasão: %d falhas\n", falhas);
    return falhas == 0 ? 0 : 1;
}
