// O caminho até o OBS, com os dois lados no mesmo programa. O OBS de verdade é testado
// em ProvaDoObs.
#include "conferir.hpp"
#include "png.hpp"

#include "vozcore/pngtube.h"
#include "vozcore/saida.hpp"

#if defined(_WIN32)
#  include "com.hpp"
#  include <d3d11_1.h>
#  include <dxgi1_2.h>
#endif

#include <chrono>
#include <string>
#include <thread>

namespace {

namespace saida = vozcore::saida;
constexpr std::uint32_t azul = 0xFF2040FF, vermelho = 0xFFFF3020;
constexpr int lado = 64;

// Uma cor calado e outra falando, na tela inteira: um quadro pela metade teria as duas.
std::string personagem(const teste::Pasta& pasta, const char* camadas = R"([{"silencio":0,"fala":1}])") {
    const auto liso = [](std::uint32_t c) { return teste::png(lado, lado, [c](int, int) { return c; }); };
    return R"({"largura":64,"altura":64,"imagens":[{"arquivo":")" + pasta.salvar("sa.png", liso(azul)) + R"(","largura":64,"altura":64},{"arquivo":")" +
           pasta.salvar("sv.png", liso(vermelho)) + R"(","largura":64,"altura":64}],"sequencias":[{"imagens":[0]},{"imagens":[1]}],"camadas":)" + camadas + "}";
}

struct Lado {
    vp_modulo* m = nullptr;
    Lado(const std::string& json, const std::string& nome, std::uint32_t por_segundo = 0, std::uint32_t modo = VP_MODO_CPU) {
        CONFERIR(vp_criar(por_segundo, &m) == VP_OK);
        tamanho(0, modo);
        CONFERIR(vp_carregar(m, json.data(), static_cast<std::uint32_t>(json.size()), nullptr) == VP_OK);
        CONFERIR(vp_definir_saida(m, nome.c_str()) == VP_OK);
    }
    ~Lado() { vp_destruir(m); }
    Lado(const Lado&) = delete;
    Lado& operator=(const Lado&) = delete;
    void tamanho(std::uint32_t n, std::uint32_t modo = VP_MODO_CPU) const {
        const vp_desenho d{n, n, 60, modo, 16, 0, 0};
        CONFERIR(vp_definir_desenho(m, &d) == VP_OK);
    }
    void falar(bool sim) const {
        vp_evento e{};
        e.tipo = VP_QUADRO;
        e.voz = sim ? 1 : 0;
        e.silencio = sim ? 0 : 1;
        e.volume_dbfs = sim ? -20.0F : -80.0F;
        vp_publicar(m, &e, 1);
    }
    void andar(int vezes = 1) const {
        for (int i = 0; i < vezes; ++i) vp_avancar(m, 10);
    }
    vp_estado estado() const {
        vp_estado e{};
        vp_ler_estado(m, &e);
        return e;
    }
    vp_saida saida() const {
        vp_saida s{};
        vp_ler_saida(m, &s);
        return s;
    }
};

std::uint32_t ponto(const std::uint8_t* p) {
    std::uint32_t c = 0;
    if (p != nullptr) std::memcpy(&c, p, 4);
    return c;
}

const std::string nome = "VozCoreTeste-" + std::to_string(saida::este_processo());

void o_obs_recebe_pela_memoria(const teste::Pasta& pasta) {
    const auto json = personagem(pasta);
    saida::Leitor obs(nome);
    CONFERIR(!obs.atualizar(true)); // o VozCore ainda está fechado
    {
        const Lado v(json, nome);
        v.andar(5);
        CONFERIR(v.saida().ligada == 1 && v.saida().recebendo == 0 && v.estado().desenhados == 0); // ninguém vendo: não desenha
        std::this_thread::sleep_for(std::chrono::milliseconds(510));
        CONFERIR(!obs.atualizar(true));
        v.andar();
        CONFERIR(obs.atualizar(true) && ponto(obs.pontos()) == azul);
        const auto& r = obs.atual();
        CONFERIR(r.meio == saida::memoria && r.largura == 64 && r.altura == 64 && r.tela_largura == 64 && r.por_segundo == 60);
        CONFERIR(v.saida().recebendo == 1 && v.saida().meio == saida::memoria && v.saida().enviados == 1);

        const auto q = obs.quadro();
        v.andar(3);
        CONFERIR(obs.atualizar(true) && obs.quadro() == q); // nada mudou, nada foi mandado
        v.falar(true);
        v.andar(3);
        CONFERIR(obs.atualizar(true) && obs.quadro() > q && ponto(obs.pontos()) == vermelho);

        v.tamanho(32); // outra qualidade: a imagem muda, o tamanho no OBS não
        v.andar();
        CONFERIR(obs.atualizar(true) && obs.atual().largura == 32 && obs.atual().tela_largura == 64 && ponto(obs.pontos()) == vermelho);

        CONFERIR(vp_carregar(v.m, nullptr, 0, nullptr) == VP_OK);
        v.andar();
        CONFERIR(!obs.atualizar(true)); // sem personagem, o OBS não mostra nada
        CONFERIR(vp_carregar(v.m, json.data(), static_cast<std::uint32_t>(json.size()), nullptr) == VP_OK);
        v.andar();
        CONFERIR(obs.atualizar(true));

        CONFERIR(vp_definir_saida(v.m, nullptr) == VP_OK);
        v.andar();
        CONFERIR(!obs.atualizar(true) && v.saida().ligada == 0);
        CONFERIR(vp_definir_saida(v.m, "com espaço") == VP_ARGUMENTO_INVALIDO);
        CONFERIR(vp_definir_saida(v.m, nome.c_str()) == VP_OK);
        v.andar();
    }
    // O VozCore fecha e abre com o OBS aberto.
    CONFERIR(!obs.atualizar(true));
    const Lado v(json, nome);
    v.andar();
    std::this_thread::sleep_for(std::chrono::milliseconds(510));
    CONFERIR(!obs.atualizar(true));
    v.andar();
    CONFERIR(obs.atualizar(true) && ponto(obs.pontos()) == azul);
    // A fonte saiu da cena: depois do prazo, para de desenhar.
    std::this_thread::sleep_for(std::chrono::milliseconds(saida::prazo_ms + 50));
    v.falar(true);
    v.andar(2);
    const auto antes = v.estado().desenhados;
    v.falar(false);
    v.andar(5);
    CONFERIR(v.saida().recebendo == 0 && v.estado().desenhados == antes);
}

// Outro personagem, de outro tamanho, sem o OBS notar mais do que a imagem nova.
void trocar_de_personagem_mantem_a_tela(const teste::Pasta& pasta) {
    const std::string troca = nome + "-t";
    const Lado v(personagem(pasta), troca);
    saida::Leitor obs(troca);
    v.andar();
    obs.atualizar(true);
    v.andar();
    CONFERIR(obs.atualizar(true) && ponto(obs.pontos()) == azul);
    const auto geracao = obs.atual().geracao;
    constexpr std::uint32_t verde = 0xFF20C040;
    // Largo e baixo: na tela de 64 × 64, ocupa a metade de baixo.
    const auto outro = R"({"largura":128,"altura":64,"imagens":[{"arquivo":")" + pasta.salvar("st.png", teste::png(128, 64, [](int, int) { return verde; })) +
                       R"(","largura":128,"altura":64}],"sequencias":[{"imagens":[0]}],"camadas":[{"silencio":0,"fala":0}]})";
    const auto carregar = [&](const vp_desenho& d) { return vp_carregar_com_desenho(v.m, outro.data(), static_cast<std::uint32_t>(outro.size()), &d, nullptr); };
    CONFERIR(carregar({64, 64, 60, VP_MODO_CPU, 16, 64, 0}) == VP_ARGUMENTO_INVALIDO); // meia tela não serve, e nada muda
    CONFERIR(vp_carregar_com_desenho(v.m, outro.data(), static_cast<std::uint32_t>(outro.size()), nullptr, nullptr) == VP_ARGUMENTO_INVALIDO);
    v.andar();
    CONFERIR(obs.atualizar(true) && ponto(obs.pontos()) == azul);
    CONFERIR(carregar({64, 64, 60, VP_MODO_CPU, 16, 64, 64}) == VP_OK);
    v.andar();
    CONFERIR(obs.atualizar(true) && obs.atual().geracao == geracao && obs.atual().tela_largura == 64 && obs.atual().tela_altura == 64);
    const auto* p = obs.pontos();
    CONFERIR(ponto(p + (10 * 64 + 32) * 4) == 0 && ponto(p + (50 * 64 + 32) * 4) == verde && ponto(p + (62 * 64 + 2) * 4) == verde);
    // Sem a tela pedida, vale a do personagem.
    CONFERIR(carregar({0, 0, 60, VP_MODO_CPU, 16, 0, 0}) == VP_OK);
    v.andar();
    CONFERIR(obs.atualizar(true) && obs.atual().largura == 128 && obs.atual().tela_largura == 128 && ponto(obs.pontos()) == verde);
}

void um_segundo_vozcore_nao_atrapalha(const teste::Pasta& pasta) {
    // Outro processo é imitado mudando o número de quem escreve.
    const std::string outro = nome + "-b";
    saida::Memoria m;
    CONFERIR(m.criar(outro, sizeof(saida::Cabecalho)));
    auto& c = *static_cast<saida::Cabecalho*>(m.dados());
    c.versao = saida::versao;
    c.processo = 1;
    c.batida = saida::agora_ms();
    c.marca = saida::marca;
    const Lado v(personagem(pasta), outro);
    v.andar(3);
    CONFERIR(v.saida().ligada == 0 && v.saida().ocupada == 1 && c.processo == 1);
    // O outro caiu no meio de uma mudança: este assume.
    c.geracao = 7;
    c.batida = saida::agora_ms() - saida::prazo_ms - 1;
    std::this_thread::sleep_for(std::chrono::milliseconds(1010));
    v.andar();
    CONFERIR(v.saida().ligada == 1 && v.saida().ocupada == 0 && c.processo == saida::este_processo() && c.geracao % 2 == 0);
}

// Quem lê é o OBS da pessoa: números absurdos não podem derrubar.
void um_cabecalho_malicioso_nao_derruba() {
    const std::string mau = nome + "-c";
    saida::Memoria m, pontos;
    CONFERIR(m.criar(mau, sizeof(saida::Cabecalho)));
    auto& c = *static_cast<saida::Cabecalho*>(m.dados());
    c.versao = saida::versao;
    c.processo = 5;
    c.quadro = 1;
    c.vez = 0xFFFFFFFF;
    c.batida = saida::agora_ms();
    c.marca = saida::marca;
    saida::Leitor obs(mau);
    std::uint32_t g = 2;
    const auto tentar = [&](std::uint32_t meio, std::uint32_t w, std::uint32_t h) {
        c.meio = meio;
        c.largura = w;
        c.altura = h;
        c.tela_largura = c.tela_altura = 64;
        c.geracao = g;
        g += 2;
        return obs.atualizar(false);
    };
    CONFERIR(!tentar(saida::memoria, 0, 64) && !tentar(saida::memoria, 5000, 64) && !tentar(saida::memoria, 0xFFFFFFFF, 0xFFFFFFFF) && !tentar(9, 64, 64));
    CONFERIR(!tentar(saida::memoria, 64, 64) && obs.pontos() == nullptr); // promete pontos que não existem
    const auto dos_pontos = saida::nome_dos_pontos(mau, 5, g);
    CONFERIR(pontos.criar(dos_pontos, 4096));
    CONFERIR(!tentar(saida::memoria, 4096, 4096) && obs.pontos() == nullptr); // a memória é menor do que diz
    c.versao = 99;
    CONFERIR(!obs.atualizar(false));
    c.marca = 0;
    saida::Memoria::apagar(dos_pontos);
    saida::Memoria::apagar(mau);
}

// Dois programas ao mesmo tempo: nenhum quadro pode chegar pela metade.
void os_quadros_chegam_inteiros(const teste::Pasta& pasta) {
    const std::string vivo = nome + "-d";
    const Lado v(personagem(pasta), vivo, 240);
    std::atomic<bool> parar{false};
    std::thread voz([&] {
        for (int i = 0; !parar; ++i) {
            v.falar(i % 2 == 0);
            if (i % 100 == 99) v.tamanho(i % 200 == 99 ? 48 : 64);
            std::this_thread::sleep_for(std::chrono::milliseconds(3));
        }
    });
    saida::Leitor obs(vivo);
    std::uint64_t ultimo = 0;
    int recebidos = 0, partidos = 0;
    const auto fim = std::chrono::steady_clock::now() + std::chrono::milliseconds(2500);
    while (std::chrono::steady_clock::now() < fim) {
        if (obs.atualizar(true) && obs.quadro() != ultimo) {
            ultimo = obs.quadro();
            if (const auto* p = obs.pontos()) {
                const auto n = static_cast<std::size_t>(obs.atual().largura) * obs.atual().altura;
                ++recebidos;
                if (ponto(p) != ponto(p + (n - 1) * 4)) ++partidos;
            }
        }
        std::this_thread::sleep_for(std::chrono::microseconds(200));
    }
    parar = true;
    voz.join();
    std::printf("saída pela memória: %d quadros recebidos, %d partidos\n", recebidos, partidos);
    CONFERIR(recebidos > 30 && partidos == 0);
}

#if defined(_WIN32)
// Outra placa aberta no lugar do OBS abre as texturas pela alça, sem passar pela memória.
void o_obs_recebe_pela_placa(const teste::Pasta& pasta) {
    using pngtube::Com;
    const std::string placa = nome + "-e";
    const Lado v(personagem(pasta), placa, 0, VP_MODO_GPU_IMITADA);
    saida::Leitor obs(placa);
    v.andar();
    obs.atualizar(true);
    v.andar(2);
    if (v.estado().usa_gpu == 0) {
        std::puts("PULADO: saída pela placa (não há Direct3D aqui).");
        return;
    }
    const bool recebe = obs.atualizar(true);
    std::printf("saída com %s: meio %u\n", v.estado().placa, v.saida().meio);
    std::size_t n = 0;
    char valor[8] = {};
    const bool exigir = getenv_s(&n, valor, sizeof valor, "VOZCORE_EXIGIR_GPU") != 0 || n > 1;
    if (v.saida().meio != saida::textura && !exigir) {
        std::puts("PULADO: esta placa não divide texturas.");
        return;
    }
    CONFERIR(recebe && obs.atual().meio == saida::textura);

    Com<ID3D11Device> outra;
    Com<ID3D11DeviceContext> contexto;
    const bool abriu = SUCCEEDED(D3D11CreateDevice(nullptr, D3D_DRIVER_TYPE_HARDWARE, nullptr, D3D11_CREATE_DEVICE_BGRA_SUPPORT, nullptr, 0, D3D11_SDK_VERSION, outra.receber(), nullptr, contexto.receber())) ||
                       SUCCEEDED(D3D11CreateDevice(nullptr, D3D_DRIVER_TYPE_WARP, nullptr, D3D11_CREATE_DEVICE_BGRA_SUPPORT, nullptr, 0, D3D11_SDK_VERSION, outra.receber(), nullptr, contexto.receber()));
    CONFERIR(abriu);
    const auto cor = [&]() -> std::uint32_t {
        Com<ID3D11Texture2D> t, copia;
        const auto alca = reinterpret_cast<HANDLE>(static_cast<std::uintptr_t>(obs.atual().alcas[obs.vez()]));
        if (FAILED(outra->OpenSharedResource(alca, __uuidof(ID3D11Texture2D), t.receber_como()))) return 1;
        const auto vez = t.como<IDXGIKeyedMutex>();
        D3D11_TEXTURE2D_DESC d{};
        t->GetDesc(&d);
        d.Usage = D3D11_USAGE_STAGING;
        d.BindFlags = d.MiscFlags = 0;
        d.CPUAccessFlags = D3D11_CPU_ACCESS_READ;
        if (!vez || d.Width != obs.atual().largura || FAILED(outra->CreateTexture2D(&d, nullptr, copia.receber())) || vez->AcquireSync(0, 100) != S_OK) return 2;
        contexto->CopyResource(copia.get(), t.get());
        vez->ReleaseSync(0);
        D3D11_MAPPED_SUBRESOURCE m{};
        if (FAILED(contexto->Map(copia.get(), 0, D3D11_MAP_READ, 0, &m))) return 3;
        const auto c = ponto(static_cast<const std::uint8_t*>(m.pData));
        contexto->Unmap(copia.get(), 0);
        return c;
    };
    CONFERIR(cor() == azul);
    for (int i = 0; i < 9; ++i) { // mais do que as três texturas
        v.falar(i % 2 == 0);
        v.andar(4);
        CONFERIR(obs.atualizar(true) && cor() == (i % 2 == 0 ? vermelho : azul));
    }
    const auto g = obs.atual().geracao;
    v.tamanho(32, VP_MODO_GPU_IMITADA);
    v.andar();
    CONFERIR(obs.atualizar(true) && obs.atual().geracao != g && obs.atual().largura == 32 && cor() == vermelho);
    // O OBS em outra placa não abre as texturas e pede a memória.
    obs.pedir_memoria();
    v.andar(3);
    CONFERIR(obs.atualizar(true) && obs.atual().meio == saida::memoria && ponto(obs.pontos()) == vermelho);
}
#endif

} // namespace

void testes_saida() {
    const teste::Pasta pasta;
    o_obs_recebe_pela_memoria(pasta);
    trocar_de_personagem_mantem_a_tela(pasta);
    um_segundo_vozcore_nao_atrapalha(pasta);
    um_cabecalho_malicioso_nao_derruba();
    os_quadros_chegam_inteiros(pasta);
#if defined(_WIN32)
    o_obs_recebe_pela_placa(pasta);
#endif
}
