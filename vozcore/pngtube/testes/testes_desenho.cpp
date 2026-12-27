#include "conferir.hpp"
#include "modulo.hpp"
#include "png.hpp"

#include <algorithm>
#include <chrono>
#include <cstdlib>
#include <string>
#include <thread>

using namespace pngtube;

namespace {

int maior_diferenca(const Pontos& a, const Pontos& b, double& media) {
    int maior = 0;
    std::int64_t soma = 0;
    for (std::size_t i = 0; i < a.p.size(); ++i)
        for (unsigned s = 0; s < 32; s += 8) {
            const int d = std::abs(static_cast<int>(a.p[i] >> s & 255U) - static_cast<int>(b.p[i] >> s & 255U));
            maior = std::max(maior, d);
            soma += d;
        }
    media = static_cast<double>(soma) / static_cast<double>(a.p.size() * 4);
    return maior;
}

// Um disco macio, para que as bordas tenham todos os valores de alfa.
std::vector<std::uint8_t> disco(int lado, std::uint32_t cor, float raio) {
    return teste::png(lado, lado, [=](int x, int y) {
        const float d = std::hypot(static_cast<float>(x) + 0.5F - static_cast<float>(lado) / 2, static_cast<float>(y) + 0.5F - static_cast<float>(lado) / 2);
        return static_cast<std::uint32_t>(std::clamp((raio - d) / 12, 0.0F, 1.0F) * 255) << 24U | cor;
    });
}

Pontos desenhar(Desenhista& d, const Quadro& q, const Figuras& f, const Matriz& tela, int w, int h) {
    Pontos p;
    bool pronta = false;
    CONFERIR(d.desenhar(q, f, tela, w, h));
    CONFERIR(d.copiar(Destino::previa, w, h, true, p, pronta) && pronta);
    return p;
}

struct Cenario {
    Figuras figuras;
    std::shared_ptr<const Cena> cena;
    explicit Cenario(const teste::Pasta& pasta) {
        const auto a = pasta.salvar("azul.png", disco(200, 0x2040FF, 90)), v = pasta.salvar("verm.png", disco(200, 0xFF3020, 60));
        cena = Cena::ler(R"({"largura":200,"altura":200,"imagens":[{"arquivo":")" + a + R"(","largura":200,"altura":200},{"arquivo":")" + v +
                         R"(","largura":200,"altura":200}],"sequencias":[{"imagens":[0]},{"imagens":[1]}],"camadas":[{"silencio":0,"fala":1}]})");
        Acervo acervo;
        Carga c;
        figuras = acervo.carregar(*cena, 1, c);
        CONFERIR(c.falhas.empty());
    }
    Parte parte(int i, float forca = 1, const Matriz& m = {}) const { return {i, cena->imagens[static_cast<std::size_t>(i)].lugar.depois(m), forca}; }
};

std::vector<std::pair<const char*, Quadro>> quadros(const Cenario& c) {
    const Parte nada;
    Quadro simples{{{c.parte(0), nada, 1, 0, 0}, {c.parte(1), nada, 0.5F, 0, 0}}, {}, {}, 0};
    Quadro girado{{{c.parte(0, 1, Matriz::em_volta({100, 100}, 0.8F, 0.6F, 30, 10, -5)), nada, 1, 0, 0}}, {}, {}, 0};
    Quadro mistura{{{c.parte(1, 0.3F), c.parte(0, 0.7F), 0.9F, 0, 0}}, {}, {}, 0};
    Quadro mascara{{{c.parte(0), nada, 1, 0, 1}}, {c.parte(1)}, {}, 0};
    Quadro cor = simples;
    cor.cor = {1, 0.5F, 0};
    cor.cor_forca = 0.6F;
    return {{"simples", simples}, {"girado", girado}, {"mistura", mistura}, {"mascara", mascara}, {"cor", cor}};
}

void o_processador_compoe_certo(const Cenario& c) {
    const auto d = criar_desenhista_cpu();
    const Parte nada;
    auto p = desenhar(*d, {{{c.parte(0), nada, 1, 0, 0}}, {}, {}, 0}, c.figuras, {}, 200, 200);
    CONFERIR(p.linha(0)[0] == 0 && p.linha(100)[100] == 0xFF2040FFU);
    p = desenhar(*d, {{{c.parte(0), nada, 1, 0, 0}, {c.parte(1), nada, 0.5F, 0, 0}}, {}, {}, 0}, c.figuras, {}, 200, 200);
    const auto meio = p.linha(100)[100];
    CONFERIR(meio >> 24U >= 254 && perto(meio >> 16U & 255U, (0x20 + 0xFF) / 2, 2) && perto(meio & 255U, (0xFF + 0x20) / 2, 2));
    // No meio da transição entre duas imagens opacas, continua opaco.
    p = desenhar(*d, {{{c.parte(1, 0.5F), c.parte(0, 0.5F), 1, 0, 0}}, {}, {}, 0}, c.figuras, {}, 200, 200);
    CONFERIR(p.linha(100)[100] >> 24U >= 254);
    p = desenhar(*d, {{{c.parte(0), nada, 1, 0, 1}}, {c.parte(1)}, {}, 0}, c.figuras, {}, 200, 200);
    CONFERIR(p.linha(100)[100] >> 24U >= 254 && p.linha(100)[25] == 0); // fora da máscara não aparece
    p = desenhar(*d, {}, c.figuras, {}, 200, 200);
    CONFERIR(std::ranges::all_of(p.p, [](auto v) { return v == 0; })); // nada fica do quadro anterior
    // Muito fora da tela, virado do avesso ou sem tamanho, não derruba.
    for (const auto& m : {Matriz::mover(1e6F, -1e6F), Matriz::escalar(-3, 5000), Matriz::escalar(0, 0), Matriz::escalar(1e-4F, 1e-4F)})
        desenhar(*d, {{{c.parte(0, 1, m), nada, 1, 0, 0}}, {}, {}, 0}, c.figuras, {}, 200, 200);
}

void a_placa_desenha_igual(const Cenario& c) {
    const auto gpu = criar_desenhista_gpu(true);
    if (!gpu) {
        // No Windows sempre existe ao menos a placa imitada; sem ela o teste não vale.
#ifdef _WIN32
        std::size_t n = 0;
        char valor[8]{};
        CONFERIR(getenv_s(&n, valor, sizeof valor, "VOZCORE_EXIGIR_GPU") != 0 || n <= 1);
#endif
        std::puts("PULADO: desenho pela placa de vídeo (não há Direct3D aqui).");
        return;
    }
    std::printf("placa: %s\n", gpu->nome().c_str());
    const auto cpu = criar_desenhista_cpu();
    for (const auto& [nome, q] : quadros(c)) {
        for (const float e : {1.0F, 1.7F, 0.45F}) {
            const int lado = static_cast<int>(200 * e);
            const auto a = desenhar(*cpu, q, c.figuras, Matriz::escalar(e, e), lado, lado);
            const auto b = desenhar(*gpu, q, c.figuras, Matriz::escalar(e, e), lado, lado);
            double media = 0;
            const int maior = maior_diferenca(a, b, media);
            std::printf("  %s x%.2f: diferença média %.2f, maior %d\n", nome, static_cast<double>(e), media, maior);
            CONFERIR(media < 1.0 && maior <= 6);
        }
    }
}

std::string personagem(const teste::Pasta& pasta) {
    return R"({"largura":200,"altura":200,"imagens":[{"arquivo":")" + pasta.salvar("azul.png", disco(200, 0x2040FF, 90)) +
           R"(","largura":200,"altura":200},{"arquivo":")" + pasta.salvar("verm.png", disco(200, 0xFF3020, 60)) +
           R"(","largura":200,"altura":200}],"sequencias":[{"imagens":[0]},{"imagens":[1]}],"camadas":[{"silencio":0,"fala":1}]})";
}

void o_modulo_mostra_a_voz(const teste::Pasta& pasta) {
    vp_modulo* m = nullptr;
    CONFERIR(vp_criar(0, &m) == VP_OK);
    const auto json = personagem(pasta);
    vp_carga carga{};
    CONFERIR(vp_carregar(m, "{}", 2, &carga) == VP_CENA_INVALIDA);
    CONFERIR(vp_carregar(m, json.data(), static_cast<std::uint32_t>(json.size()), &carga) == VP_OK);
    CONFERIR(carga.usadas == 2 && carga.lidas == 2 && carga.falhas == 0);
    const vp_desenho d{100, 100, 30, VP_MODO_CPU, 64, 0, 0};
    CONFERIR(vp_definir_desenho(m, &d) == VP_OK);
    std::vector<std::uint32_t> p(100U * 100U);
    std::uint32_t w = 0, h = 0;
    std::uint64_t n = 0;
    const auto ler = [&] { return vp_ler_previa(m, reinterpret_cast<std::uint8_t*>(p.data()), static_cast<std::uint32_t>(p.size() * 4), &w, &h, &n); };
    vp_avancar(m, 10);
    CONFERIR(ler() == VP_SEM_DADOS); // ninguém pediu: não desenha à toa
    vp_pedir_previa(m, 100, 100);
    vp_avancar(m, 10);
    CONFERIR(ler() == VP_OK && w == 100 && h == 100 && p[50 * 100 + 50] == 0xFF2040FFU);
    vp_avancar(m, 10);
    CONFERIR(ler() == VP_SEM_DADOS); // nada mudou

    vp_evento e{};
    e.tipo = VP_QUADRO;
    e.voz = 1;
    e.volume_dbfs = -20;
    for (int i = 0; i < 5; ++i) {
        vp_publicar(m, &e, 1);
        vp_avancar(m, 10);
    }
    CONFERIR(ler() == VP_OK && p[50 * 100 + 50] == 0xFFFF3020U);
    vp_estado s{};
    CONFERIR(vp_ler_estado(m, &s) == VP_OK && s.usa_gpu == 0 && s.desenhados == 2 && s.repetidos == 5 && std::string(s.placa) == "Processador");
    CONFERIR(vp_carregar(m, nullptr, 0, nullptr) == VP_OK);
    vp_avancar(m, 10);
    CONFERIR(ler() == VP_OK && p[50 * 100 + 50] == 0); // sem personagem, transparente
    const vp_desenho ruim{100, 0, 30, 0, 0, 0, 0};
    CONFERIR(vp_definir_desenho(m, &ruim) == VP_ARGUMENTO_INVALIDO);
    vp_destruir(m);
}

// Uma placa que falha a cada tantos desenhos, como quando o driver reinicia.
int falhar_a_cada = 0;
int abertas = 0;
class PlacaRuim final : public Desenhista {
public:
    bool desenhar(const Quadro& q, const Figuras& f, const Matriz& t, int w, int h) override { return ++vezes_ < falhar_a_cada && cpu_->desenhar(q, f, t, w, h); }
    bool copiar(Destino d, int w, int h, bool e, Pontos& s, bool& p) override { return cpu_->copiar(d, w, h, e, s, p); }
    bool usa_gpu() const noexcept override { return true; }
    const std::string& nome() const noexcept override { return nome_; }
    std::size_t bytes() const noexcept override { return cpu_->bytes(); }

private:
    std::unique_ptr<Desenhista> cpu_ = criar_desenhista_cpu();
    int vezes_ = 0;
    std::string nome_ = "Placa ruim";
};

void volta_depois_de_uma_falha(const teste::Pasta& pasta) {
    const auto rodar = [&](int a_cada) {
        falhar_a_cada = a_cada;
        abertas = 0;
        Modulo m(0, [](bool) -> std::unique_ptr<Desenhista> {
            ++abertas;
            return std::make_unique<PlacaRuim>();
        });
        vp_carga c{};
        auto json = personagem(pasta);
        json.replace(json.find("\"camadas\":[{"), 12, "\"camadas\":[{\"movimentos\":[{\"gesto\":2,\"amplitude\":9}],");
        CONFERIR(m.carregar(json, c) == VP_OK);
        m.pedir_previa(200, 200);
        for (int i = 0; i < 500; ++i) m.avancar(10);
        return m.estado();
    };
    auto e = rodar(400); // uma falha: abre a placa de novo e segue nela
    CONFERIR(e.recuperacoes == 1 && e.usa_gpu == 1 && abertas == 2 && e.desenhados >= 490);
    e = rodar(1); // falha sempre: depois de três tentativas, o processador assume
    CONFERIR(e.recuperacoes == 3 && e.usa_gpu == 0 && abertas == 3 && e.desenhados >= 490);
}

// Trocar tudo o tempo todo, de várias threads, com o desenho rodando.
void aguenta_mudancas_ao_vivo(const teste::Pasta& pasta) {
    vp_modulo* m = nullptr;
    CONFERIR(vp_criar(120, &m) == VP_OK);
    const auto json = personagem(pasta);
    std::thread voz([&] {
        vp_evento e{};
        e.tipo = VP_QUADRO;
        e.volume_dbfs = -20;
        for (int i = 0; i < 1000; ++i) {
            e.voz = i / 10 % 2 == 0 ? 1 : 0;
            vp_publicar(m, &e, 1);
            std::this_thread::sleep_for(std::chrono::milliseconds(1));
        }
    });
    std::vector<std::uint8_t> p(300U * 300U * 4U);
    std::uint64_t n = 0, lidas = 0;
    for (std::uint32_t i = 0; i < 200; ++i) {
        const vp_desenho d{i % 3 == 0 ? 0U : 100 + i, i % 3 == 0 ? 0U : 150U, 60 + i % 2 * 60, i % 50 == 0 ? static_cast<std::uint32_t>(VP_MODO_CPU) : static_cast<std::uint32_t>(VP_MODO_GPU_IMITADA), 1, 0, 0};
        if (i % 10 == 0) vp_definir_desenho(m, &d);
        vp_pedir_previa(m, 100 + i / 20 * 20, 100);
        vp_carregar(m, i % 7 == 0 ? nullptr : json.data(), i % 7 == 0 ? 0 : static_cast<std::uint32_t>(json.size()), nullptr);
        vp_ativar_expressao(m, i);
        vp_cancelar_expressao(m, -1);
        std::uint32_t w = 0, h = 0;
        lidas += vp_ler_previa(m, p.data(), static_cast<std::uint32_t>(p.size()), &w, &h, &n) == VP_OK ? 1 : 0;
        std::this_thread::sleep_for(std::chrono::milliseconds(5));
    }
    voz.join();
    vp_estado s{};
    vp_ler_estado(m, &s);
    CONFERIR(lidas > 20 && s.recuperacoes == 0);
    std::printf("ao vivo: %s, %llu desenhos, média de %.2f ms, maior %.2f ms\n", s.placa, static_cast<unsigned long long>(s.desenhados),
                static_cast<double>(s.desenho_ms), static_cast<double>(s.maior_desenho_ms));
    vp_destruir(m);
}

} // namespace

void testes_desenho() {
    const teste::Pasta pasta;
    const Cenario c(pasta);
    o_processador_compoe_certo(c);
    a_placa_desenha_igual(c);
    o_modulo_mostra_a_voz(pasta);
    volta_depois_de_uma_falha(pasta);
    aguenta_mudancas_ao_vivo(pasta);
}
