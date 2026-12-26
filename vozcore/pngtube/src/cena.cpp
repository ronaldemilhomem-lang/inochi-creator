#include "cena.hpp"

#include "json.hpp"

#include <algorithm>
#include <cmath>

namespace pngtube {
namespace {

constexpr int maximo_de_imagens = 1000;
constexpr int maximo_de_itens = 2000;
constexpr float longe = 100'000;

template <typename E>
E opcao(const Json& j, E padrao, E ultimo) {
    return static_cast<E>(j.inteiro(static_cast<int>(padrao), 0, static_cast<int>(ultimo)));
}

struct Montagem {
    Cena c;
    bool certa = true;

    int ligacao(const Json& j, std::size_t quantos) {
        const int i = j.inteiro(-1, -1, maximo_de_itens);
        if (i >= static_cast<int>(quantos)) certa = false;
        return i;
    }
    int sequencia(const Json& j) { return ligacao(j, c.sequencias.size()); }

    Movimento movimento(const Json& j) {
        Movimento m;
        m.gesto = opcao(j["gesto"], Gesto::respiracao, Gesto::volume);
        m.quando = opcao(j["quando"], Quando::sempre, Quando::ao_falar);
        m.amplitude = j["amplitude"].numero(0, -longe, longe);
        m.periodo_ms = j["periodo"].numero(1000, 30, 600'000);
        m.voz_na_amplitude = j["vozNaAmplitude"].numero(0, 0, 1);
        m.voz_na_velocidade = j["vozNaVelocidade"].numero(0, 0, 1);
        m.curva = opcao(j["curva"], Curva::suave, Curva::quica);
        return m;
    }

    void imagem(const Json& j) {
        Imagem i;
        i.arquivo = j["arquivo"].texto();
        i.largura = j["largura"].inteiro(0, 0, 16384);
        i.altura = j["altura"].inteiro(0, 0, 16384);
        if (i.largura == 0 || i.altura == 0 || i.arquivo.empty()) certa = false;
        // O ponto de alinhamento da imagem cai no mesmo ponto da tela, mais o deslocamento.
        const float ax = j["alinharX"].numero(0.5F, 0, 1);
        const float ay = j["alinharY"].numero(1, 0, 1);
        const float escala = j["escala"].numero(1, 0.001F, 100);
        const auto w = static_cast<float>(i.largura);
        const auto h = static_cast<float>(i.altura);
        i.lugar = Matriz::mover(-ax * w, -ay * h)
                      .depois(Matriz::escalar(j["espelhar"].logico(false) ? -escala : escala, escala))
                      .depois(Matriz::girar(j["rotacao"].numero(0, -3600, 3600)))
                      .depois(Matriz::mover(ax * static_cast<float>(c.largura) + j["x"].numero(0, -longe, longe),
                                            ay * static_cast<float>(c.altura) + j["y"].numero(0, -longe, longe)));
        const auto& cor = j["tirarCor"].lista();
        if (cor.size() == 3) {
            i.tirar_cor = true;
            for (std::size_t k = 0; k < 3; ++k) i.cor[k] = static_cast<std::uint8_t>(cor[k].inteiro(0, 0, 255));
            i.tolerancia = j["tolerancia"].numero(0.1F, 0, 1);
        }
        c.imagens.push_back(std::move(i));
    }

    void sequencia_nova(const Json& j) {
        Sequencia s;
        for (const auto& i : j["imagens"].lista()) {
            const int n = ligacao(i, c.imagens.size());
            if (n < 0) certa = false;
            s.imagens.push_back(n);
        }
        s.por_segundo = j["porSegundo"].numero(8, 0.1F, 60);
        s.modo = opcao(j["modo"], Modo::continua, Modo::aleatoria);
        s.voz_na_velocidade = j["vozNaVelocidade"].numero(0, 0, 1);
        s.transicao_ms = j["transicao"].numero(0, -1, 5000); // -1 nunca mistura, nem na boca
        s.curva = opcao(j["curva"], Curva::suave, Curva::quica);
        const auto n = static_cast<int>(s.imagens.size());
        for (const auto& d : j["duracoes"].lista()) s.duracoes.push_back(d.numero(125, 5, 600'000));
        if (s.duracoes.size() > s.imagens.size()) s.duracoes.resize(s.imagens.size());
        s.vezes = j["vezes"].inteiro(0, 0, 100'000);
        s.inverso = j["inverso"].logico(false);
        s.entrada = j["entrada"].inteiro(0, 0, n);
        s.saida = j["saida"].inteiro(0, 0, n - s.entrada);
        c.sequencias.push_back(std::move(s));
    }

    // `quantos` corta uma árvore grande demais, e `fundo`, uma que nunca acaba.
    Condicao condicao(const Json& j, int& quantos, int fundo = 0) {
        Condicao k;
        if (--quantos < 0 || fundo > 6) {
            certa = false;
            return k;
        }
        k.tipo = opcao(j["tipo"], Condicao::todas, Condicao::valendo);
        k.negar = j["negar"].logico(false);
        k.a = j["a"].numero(0, -200, 3'600'000);
        k.b = j["b"].numero(0, 0, 3'600'000);
        k.numero = j["numero"].inteiro(-1, -1, 1'000'000'000);
        k.opcao = j["opcao"].logico(false);
        k.memoria_ms = j["memoria"].numero(1000, 0, 600'000);
        if (k.tipo == Condicao::intervalo || k.tipo == Condicao::aleatorio) {
            k.a = std::max(k.a, 100.0F);
            k.b = std::max(k.a, k.b);
        }
        if (k.tipo > Condicao::qualquer) return k;
        for (const auto& f : j["filhas"].lista()) k.filhas.push_back(condicao(f, quantos, fundo + 1));
        return k;
    }
    // Uma expressão pode esperar por outra que ainda não foi lida.
    void conferir(const Condicao& k) {
        if (k.tipo >= Condicao::comecou && (k.numero < 0 || k.numero >= static_cast<int>(c.expressoes.size()))) certa = false;
        for (const auto& f : k.filhas) conferir(f);
    }
    Condicao condicao_de(const Json& j) {
        int quantos = 64;
        return j.nulo() ? Condicao{} : condicao(j, quantos);
    }

    void camada(const Json& j) {
        Camada k;
        k.pai = j["pai"].inteiro(-1, -1, maximo_de_itens);
        k.visivel = j["visivel"].logico(true);
        k.opacidade = j["opacidade"].numero(1, 0, 1);
        k.x = j["x"].numero(0, -longe, longe);
        k.y = j["y"].numero(0, -longe, longe);
        k.escala = j["escala"].numero(1, 0.001F, 100);
        k.rotacao = j["rotacao"].numero(0, -3600, 3600);
        k.origem.x = j["origemX"].numero(0.5F, -10, 10) * static_cast<float>(c.largura);
        k.origem.y = j["origemY"].numero(1, -10, 10) * static_cast<float>(c.altura);
        k.mascara = j["mascara"].inteiro(-1, -1, maximo_de_itens);
        k.vinculo = j["vinculo"].inteiro(-1, -1, maximo_de_itens);
        k.vinculo_forca = j["vinculoForca"].numero(1, -10, 10);
        k.vinculo_atraso_ms = j["vinculoAtraso"].numero(0, 0, 5000);
        k.silencio = sequencia(j["silencio"]);
        k.fala = sequencia(j["fala"]);
        k.piscada = sequencia(j["piscada"]);
        k.piscada_falando = sequencia(j["piscadaFalando"]);
        k.piscada_de_ms = j["piscadaDe"].numero(2500, 100, 600'000);
        k.piscada_ate_ms = std::max(k.piscada_de_ms, j["piscadaAte"].numero(6000, 100, 600'000));
        k.piscada_sozinha = j["piscadaSozinha"].logico(true);
        k.piscada_vezes = j["piscadaVezes"].inteiro(1, 1, 20);
        k.piscada_ms = j["piscadaMs"].numero(0, 0, 60'000);
        k.piscada_quando = opcao(j["piscadaQuando"], Quando::sempre, Quando::calado);
        k.reveza = j["reveza"].inteiro(-1, -1, maximo_de_itens);
        k.reveza_corpo = j["revezaCorpo"].inteiro(-1, -1, maximo_de_itens);
        k.cobre_a_fala = j["cobreAFala"].logico(false);
        const auto& boca = j["boca"].lista();
        for (std::size_t v = 0; v < std::min<std::size_t>(boca.size(), visemas); ++v) {
            k.boca[v] = sequencia(boca[v]);
            k.tem_boca = k.tem_boca || k.boca[v] >= 0;
        }
        for (const auto& m : j["movimentos"].lista()) k.movimentos.push_back(movimento(m));
        c.camadas.push_back(std::move(k));
    }

    void expressao(const Json& j) {
        Expressao e;
        e.id = j["id"].texto();
        e.prioridade = j["prioridade"].inteiro(0, -1000, 1000);
        e.duracao_ms = j["duracao"].numero(3000, 0, 3'600'000);
        e.entrada_ms = j["entradaMs"].numero(150, 0, 10'000);
        e.saida_ms = j["saidaMs"].numero(150, 0, 10'000);
        e.entrada = opcao(j["entrada"], Efeito::nenhum, Efeito::pular);
        e.saida = opcao(j["saida"], Efeito::nenhum, Efeito::pular);
        for (const auto& t : j["trocas"].lista()) {
            const int k = ligacao(t["camada"], c.camadas.size());
            if (k < 0) certa = false;
            e.trocas.push_back({k, sequencia(t["silencio"]), sequencia(t["fala"]), t["manterBoca"].logico(false)});
        }
        for (const auto& m : j["movimentos"].lista()) {
            const int k = ligacao(m["camada"], c.camadas.size());
            if (k < 0) certa = false;
            e.movimentos.push_back({k, movimento(m)});
        }
        const auto& cor = j["cor"].lista();
        if (cor.size() == 3) {
            for (std::size_t k = 0; k < 3; ++k) e.cor[k] = static_cast<float>(cor[k].inteiro(0, 0, 255)) / 255;
            e.cor_forca = j["corForca"].numero(0, 0, 1);
        }
        e.se_ja = opcao(j["seJa"], SeJa::renovar, SeJa::enfileirar);
        e.comecar = condicao_de(j["comecar"]);
        e.terminar = condicao_de(j["terminar"]);
        e.enquanto_valer = j["enquantoValer"].logico(false);
        e.intervalo_ms = j["intervalo"].numero(0, 0, 3'600'000);
        c.expressoes.push_back(std::move(e));
    }

    void comando(const Json& j) {
        Comando k;
        k.gatilho = opcao(j["gatilho"], Gatilho::palavra, Gatilho::entonacao);
        for (const auto& p : j["palavras"].lista()) k.palavras.push_back(static_cast<std::uint32_t>(p.inteiro(0, 0, 1'000'000'000)));
        k.janela_ms = j["janela"].numero(2500, 100, 60'000);
        k.confianca = j["confianca"].numero(0.7F, 0, 1);
        k.sozinha = j["sozinha"].logico(false);
        k.limite = j["limite"].numero(0, -200, 5000);
        k.acima = j["acima"].logico(true);
        k.durante_ms = j["durante"].numero(200, 0, 60'000);
        k.intervalo_ms = j["intervalo"].numero(1500, 0, 3'600'000);
        k.acao = opcao(j["acao"], Acao::ativar, Acao::piscar);
        for (const auto& e : j["expressoes"].lista()) {
            const int n = ligacao(e, c.expressoes.size());
            if (n < 0) certa = false;
            k.expressoes.push_back(n);
        }
        k.condicao = condicao_de(j["condicao"]);
        k.duracao_ms = j["duracao"].numero(-1, -1, 3'600'000);
        k.tem_prioridade = j["prioridade"].inteiro(-5000, -5000, 1000) >= -1000;
        if (k.tem_prioridade) k.prioridade = j["prioridade"].inteiro(0, -1000, 1000);
        if (k.gatilho == Gatilho::palavra && k.palavras.empty()) certa = false;
        c.comandos.push_back(std::move(k));
    }
};

} // namespace

float aplicar(Curva curva, float t) noexcept {
    t = std::clamp(t, 0.0F, 1.0F);
    switch (curva) {
    case Curva::linear: return t;
    case Curva::suave: return t * t * (3 - 2 * t);
    case Curva::acelera: return t * t;
    case Curva::desacelera: return 1 - (1 - t) * (1 - t);
    case Curva::elastica: {
        const float s = 1.70158F, u = t - 1;
        return 1 + (s + 1) * u * u * u + s * u * u;
    }
    case Curva::quica: {
        constexpr float n = 7.5625F, d = 2.75F;
        if (t < 1 / d) return n * t * t;
        if (t < 2 / d) { t -= 1.5F / d; return n * t * t + 0.75F; }
        if (t < 2.5F / d) { t -= 2.25F / d; return n * t * t + 0.9375F; }
        t -= 2.625F / d;
        return n * t * t + 0.984375F;
    }
    }
    return t;
}

std::shared_ptr<const Cena> Cena::ler(std::string_view json) {
    const auto lido = Json::ler(json);
    if (!lido) return nullptr;
    const Json& j = *lido;
    Montagem m;
    m.c.id = j["id"].texto();
    m.c.largura = j["largura"].inteiro(0, 0, 8192);
    m.c.altura = j["altura"].inteiro(0, 0, 8192);
    if (m.c.largura == 0 || m.c.altura == 0) return nullptr;
    for (const char* nome : {"sequencias", "camadas", "expressoes", "comandos"})
        if (j[nome].lista().size() > static_cast<std::size_t>(maximo_de_itens)) return nullptr;
    if (j["imagens"].lista().size() > static_cast<std::size_t>(maximo_de_imagens)) return nullptr;
    for (const auto& i : j["imagens"].lista()) m.imagem(i);
    for (const auto& s : j["sequencias"].lista()) m.sequencia_nova(s);
    for (const auto& k : j["camadas"].lista()) m.camada(k);
    const auto n = static_cast<int>(m.c.camadas.size());
    for (int i = 0; i < n; ++i) {
        auto& k = m.c.camadas[static_cast<std::size_t>(i)];
        if (k.pai >= n || k.mascara >= n || k.vinculo >= n || k.mascara == i || k.vinculo == i) return nullptr;
        m.c.ordem.push_back(i);
    }
    // Quantos pais há acima de cada camada. Mais do que camadas quer dizer um círculo.
    std::vector<int> fundo(static_cast<std::size_t>(n));
    for (int i = 0; i < n; ++i)
        for (int k = i; (k = m.c.camadas[static_cast<std::size_t>(k)].pai) >= 0;)
            if (++fundo[static_cast<std::size_t>(i)] > n) return nullptr;
    std::stable_sort(m.c.ordem.begin(), m.c.ordem.end(), [&](int a, int b) { return fundo[static_cast<std::size_t>(a)] < fundo[static_cast<std::size_t>(b)]; });
    for (const auto& e : j["expressoes"].lista()) m.expressao(e);
    for (const auto& k : j["comandos"].lista()) m.comando(k);
    for (const auto& e : m.c.expressoes) {
        m.conferir(e.comecar);
        m.conferir(e.terminar);
    }
    for (const auto& k : m.c.comandos) m.conferir(k.condicao);

    const Json& b = j["boca"];
    auto& o = m.c.boca;
    o.fonemas = b["fonemas"].logico(true);
    o.confianca = b["confianca"].numero(o.confianca, 0, 1);
    o.volume_minimo = b["volumeMinimo"].numero(o.volume_minimo, -120, 0);
    o.estabilidade_ms = b["estabilidade"].numero(o.estabilidade_ms, 0, 1000);
    o.duracao_minima_ms = b["duracaoMinima"].numero(o.duracao_minima_ms, 0, 2000);
    o.transicao_ms = b["transicao"].numero(o.transicao_ms, 0, 1000);
    for (const auto& s : b["sons"].lista())
        o.sons.push_back({s["som"].texto(), s["visema"].inteiro(desconhecido, 0, visemas - 1)});
    if (!m.certa) return nullptr;
    return std::make_shared<const Cena>(std::move(m.c));
}

} // namespace pngtube
