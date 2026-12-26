// Protótipo: mede cada trecho entre pausas contra cada palavra cadastrada.
// Uso: trechos modelo.vzf amostras.wav lista.txt [--pausa-geral] [--adaptar | --adaptar-sons] arquivo.wav...
//
// lista.txt: uma palavra por linha: texto<TAB>primeiro quadro<TAB>quadros... (lugares em amostras.wav)
// Saída, separada por TAB:
//   A palavra e o que é normal para ela: dtw entre as amostras, dtw com as outras palavras,
//     nota média, duração (log), dtw entre as amostras pelos sons e sem a média
//   M arquivo palavra inicio duracao confianca isolada            (o motor de hoje)
//   T arquivo trecho inicio duracao                               (trecho entre pausas)
//   P arquivo trecho palavra medidas...                           (ver `nomes`, em juiz.py)
//
// O motor de hoje procura a palavra em qualquer ponto da fala. Aqui o trecho inteiro
// entre duas pausas precisa ser a palavra, com silêncio permitido só nas pontas.
#include "palavras.hpp"
#include "passar.hpp"

#include <cmath>
#include <cstdio>
#include <cstring>
#include <fstream>
#include <map>
#include <sstream>

using namespace vozcore;

namespace {
constexpr float infinito = std::numeric_limits<float>::infinity();
constexpr std::size_t pausa = 20;  // quadros de silêncio que fecham um trecho
constexpr std::size_t margem = 10; // quadros a mais em cada ponta

struct Som { // tudo o que se guarda de um arquivo, quadro a quadro
    std::vector<float> x, logs, chances, ganho;
    std::vector<bool> silencio;
    std::vector<Mfcc> mfcc;
    std::size_t quadros() const { return ganho.size(); }
};

struct Medida {
    bool valida = false;
    std::size_t de = 0, ate = 0; // sem o silêncio das pontas
    float folga = 0, media = 0, pior = 0, rival = 0;
    std::map<std::uint16_t, float> sons; // nota de cada som, pelo nó em que começa
};

// A palavra, com silêncio opcional antes e depois.
Rede com_pontas(const Rede& p) {
    Rede r = p;
    const auto n = static_cast<std::uint16_t>(p.estado.size());
    for (std::uint8_t e = 0; e < 3; ++e) { // antes
        r.estado.push_back(e);
        r.antes.push_back({e == 0 ? Rede::entrada : static_cast<std::uint16_t>(n + e - 1)});
    }
    for (std::uint16_t s = 0; s < n; ++s)
        if (std::find(p.antes[s].begin(), p.antes[s].end(), Rede::entrada) != p.antes[s].end()) r.antes[s].push_back(static_cast<std::uint16_t>(n + 2));
    for (std::uint8_t e = 0; e < 3; ++e) { // depois
        r.estado.push_back(e);
        r.antes.push_back(e == 0 ? p.saidas : std::vector<std::uint16_t>{static_cast<std::uint16_t>(n + 2 + e)});
    }
    r.saidas.push_back(static_cast<std::uint16_t>(n + 5));
    return r;
}

Medida medir(const Rede& palavra, const Rede& rede, const Som& s, std::size_t de, std::size_t ate, std::size_t E) {
    Medida m;
    const auto c = alinhar(rede, std::span(s.logs).subspan(de * E, (ate - de) * E), E);
    if (c.empty()) return m;
    const std::size_t n = palavra.estado.size();
    std::size_t a = 0, b = c.size();
    while (a < b && c[a] >= n) ++a;
    while (b > a && c[b - 1] >= n) --b;
    if (b - a < 6) return m;
    m.valida = true;
    m.de = de + a;
    m.ate = de + b;
    const std::size_t F = E / 3;
    int sons = 0;
    m.rival = -infinito;
    std::vector<float> troca(F);
    float soma = 0;
    std::size_t inicio = a;
    for (std::size_t t = a; t < b; ++t) {
        const auto e = palavra.estado[c[t]];
        const float* logs = s.logs.data() + (de + t) * E;
        m.folga += logs[e] - s.ganho[de + t];
        soma += s.chances[(de + t) * F + e / 3U];
        for (std::size_t g = 1; g < F; ++g) troca[g] += logs[3 * g + e % 3U] - logs[e];
        const bool fim = t + 1 == b || (palavra.estado[c[t + 1]] % 3 == 0 && c[t + 1] != c[t]);
        if (!fim) continue;
        const float nota = soma / static_cast<float>(t + 1 - inicio);
        m.sons[c[inicio]] = nota;
        m.media += nota;
        m.pior = std::min(m.pior, nota);
        ++sons;
        // A palavra vizinha: igual a esta, com este som trocado pelo melhor dos outros.
        for (std::size_t g = 1; g < F; ++g)
            if (g != e / 3U) m.rival = std::max(m.rival, troca[g]);
        std::fill(troca.begin(), troca.end(), 0.0F);
        soma = 0;
        inicio = t + 1;
    }
    m.media /= static_cast<float>(sons);
    m.folga /= static_cast<float>(b - a);
    return m;
}

bool ouvir(const std::string& arquivo, Reconhecedor& r, Som& s, Vocabulario* v, std::vector<PalavraOuvida>* ouvidas) {
    s = {};
    if (v) v->reiniciar();
    return passar(arquivo, r, [&](const std::optional<FonemaOuvido>&) {
        if (!r.pontuou()) return;
        const auto l = r.logs();
        s.x.insert(s.x.end(), r.projetado().begin(), r.projetado().end());
        s.logs.insert(s.logs.end(), l.begin(), l.end());
        s.chances.resize(s.chances.size() + l.size() / 3);
        chance_dos_sons(l, std::span(s.chances).last(l.size() / 3));
        s.ganho.push_back(r.ganho());
        s.silencio.push_back(r.em_silencio());
        s.mfcc.push_back(r.mfcc_central());
        if (v)
            if (const auto p = v->processar(l, r.ganho(), r.em_silencio(), r.projetado())) ouvidas->push_back(*p);
    });
}

// Os sons de um trecho como chances de cada fonema (raiz, para a distância de Hellinger). Muda
// menos com o microfone do que o som em si.
std::vector<float> em_sons(const Som& s, std::size_t de, std::size_t ate, std::size_t F) {
    std::vector<float> v((ate - de) * F);
    for (std::size_t i = 0; i < v.size(); ++i) v[i] = std::exp(0.5F * s.chances[de * F + i]);
    return v;
}

// O trecho sem a própria média: tira o que é do microfone e da sala.
std::vector<float> sem_media(std::vector<float> x, std::size_t D) {
    const std::size_t T = x.size() / D;
    for (std::size_t i = 0; i < D; ++i) {
        float m = 0;
        for (std::size_t t = 0; t < T; ++t) m += x[t * D + i] / static_cast<float>(T);
        for (std::size_t t = 0; t < T; ++t) x[t * D + i] -= m;
    }
    return x;
}

struct Palavra {
    std::string texto;
    Rede rede, pontas;
    std::vector<std::pair<std::size_t, std::size_t>> lugares;
    std::vector<Amostra> amostras;
    std::vector<std::vector<float>> x, sons_x, x_sem_media; // cada amostra, sem o silêncio das pontas
    std::map<std::uint16_t, std::pair<float, int>> sons;
    float entre = 0, outras = 0, media = 0, duracao = 0;
};
} // namespace

int main(int argc, char** argv) {
    if (argc < 5) return 2;
    auto modelo = ModeloFonetico::carregar(argv[1]);
    std::ifstream lista(argv[3]);
    if (!modelo || !lista) return 1;
    std::vector<Palavra> palavras;
    for (std::string linha; std::getline(lista, linha);) {
        std::istringstream campos(linha);
        Palavra p;
        std::getline(campos, p.texto, '\t');
        for (std::size_t de, n; campos >> de >> n;) p.lugares.emplace_back(de, n);
        p.rede = Rede::criar(p.texto);
        if (p.rede.estado.empty()) { std::fprintf(stderr, "Sem som: %s\n", p.texto.c_str()); return 1; }
        p.pontas = com_pontas(p.rede);
        palavras.push_back(std::move(p));
    }
    Som gravadas, som;
    {
        Reconhecedor r(modelo);
        if (!ouvir(argv[2], r, gravadas, nullptr, nullptr)) return 1;
    }
    std::vector<Exemplo> exemplos;
    for (auto& p : palavras)
        for (const auto& [de, n] : p.lugares) {
            Amostra a;
            for (std::size_t t = de - modelo->lado; t < std::min(de + n + modelo->lado, gravadas.quadros()); ++t)
                a.insert(a.end(), gravadas.mfcc[t].begin(), gravadas.mfcc[t].end());
            p.amostras.push_back(a);
            exemplos.push_back({p.texto, std::move(a)});
        }
    int primeiro = 4;
    // --adaptar: como o aplicativo faz com as amostras da pessoa. --adaptar-sons: o mesmo, sem
    // mexer no silêncio, que as amostras não ensinam. --pausa-geral: a pausa vem do modelo de
    // antes de adaptar, que conhece melhor o que não é fala.
    const auto geral = modelo;
    bool pausa_geral = false;
    if (std::strcmp(argv[primeiro], "--pausa-geral") == 0) { pausa_geral = true; ++primeiro; }
    if (std::strncmp(argv[primeiro], "--adaptar", 9) == 0) {
        if (const auto novo = modelo->adaptar(exemplos)) {
            auto copia = std::make_shared<ModeloFonetico>(*novo);
            if (std::strcmp(argv[primeiro], "--adaptar-sons") == 0)
                std::copy_n(modelo->media.begin(), 3 * modelo->misturas * modelo->dimensao, copia->media.begin());
            modelo = copia;
        }
        ++primeiro;
        Reconhecedor r(modelo);
        ouvir(argv[2], r, gravadas, nullptr, nullptr);
    }
    const std::size_t D = modelo->dimensao, E = modelo->estados;
    Reconhecedor r(modelo);
    Reconhecedor r_geral(geral);
    Som som_geral;
    Vocabulario hoje(modelo);
    for (std::size_t i = 0; i < palavras.size(); ++i) {
        auto& p = palavras[i];
        if (!hoje.cadastrar(static_cast<std::uint32_t>(i + 1), p.texto, p.amostras)) return 1;
        for (const auto& [de, n] : p.lugares) {
            const auto m = medir(p.rede, p.pontas, gravadas, de - margem, std::min(de + n + margem, gravadas.quadros()), E);
            if (!m.valida) continue;
            p.x.emplace_back(gravadas.x.begin() + static_cast<std::ptrdiff_t>(m.de * D), gravadas.x.begin() + static_cast<std::ptrdiff_t>(m.ate * D));
            p.x_sem_media.push_back(sem_media(p.x.back(), D));
            p.sons_x.push_back(em_sons(gravadas, m.de, m.ate, E / 3));
            p.media += m.media;
            p.duracao += std::log(static_cast<float>(m.ate - m.de));
            for (const auto& [no, nota] : m.sons) {
                p.sons[no].first += nota;
                ++p.sons[no].second;
            }
        }
        if (p.x.empty()) { // continua só com o modelo geral, como se não houvesse amostras
            std::fprintf(stderr, "Sem amostra que sirva: %s\n", p.texto.c_str());
            p.entre = p.outras = 1;
            p.media = -2;
            p.duracao = std::log(50.0F);
            continue;
        }
        p.media /= static_cast<float>(p.x.size());
        p.duracao /= static_cast<float>(p.x.size());
    }
    // O normal da palavra: a que distância cada amostra fica da mais próxima das outras da
    // mesma palavra, e da mais próxima das outras palavras.
    const auto perto = [](const std::vector<float>& a, const std::vector<std::vector<float>>& bs, std::size_t dimensao, const std::vector<float>* fora) {
        float d = 3;
        for (const auto& b : bs)
            if (&b != fora) d = std::min(d, distancia_dtw(a, b, dimensao, d));
        return d;
    };
    const auto menor = [&](const std::vector<float>& a, const Palavra& p, const std::vector<float>* fora) {
        float d = 3;
        for (const auto& b : p.x)
            if (&b != fora) d = std::min(d, distancia_dtw(a, b, D, d));
        return d;
    };
    for (std::size_t i = 0; i < palavras.size(); ++i) {
        auto& p = palavras[i];
        for (const auto& a : p.x) {
            p.entre += menor(a, p, &a) / static_cast<float>(p.x.size());
            float outra = 3;
            for (std::size_t j = 0; j < palavras.size(); ++j)
                if (j != i) outra = std::min(outra, menor(a, palavras[j], nullptr));
            p.outras += outra / static_cast<float>(p.x.size());
        }
        float entre_sons = 0, entre_sem_media = 0;
        for (const auto& a : p.sons_x) entre_sons += perto(a, p.sons_x, E / 3, &a) / static_cast<float>(p.x.size());
        for (const auto& a : p.x_sem_media) entre_sem_media += perto(a, p.x_sem_media, D, &a) / static_cast<float>(p.x.size());
        std::printf("A\t%zu\t%.4f\t%.4f\t%.4f\t%.4f\t%.4f\t%.4f\n", i + 1, p.entre, p.outras, p.media, p.duracao, entre_sons, entre_sem_media);
    }

    for (int a = primeiro; a < argc; ++a) {
        std::vector<PalavraOuvida> ouvidas;
        if (!ouvir(argv[a], r, som, &hoje, &ouvidas)) return 1;
        if (pausa_geral) {
            if (!ouvir(argv[a], r_geral, som_geral, nullptr, nullptr)) return 1;
            for (std::size_t t = 0; t < som.quadros(); ++t) som.silencio[t] = som.silencio[t] || som_geral.silencio[t];
        }
        for (const auto& o : ouvidas)
            std::printf("M\t%s\t%u\t%llu\t%u\t%.5f\t%d\n", argv[a], o.id, static_cast<unsigned long long>(o.inicio), o.duracao, o.confianca, o.isolada ? 1 : 0);
        std::size_t quieto = pausa, inicio = 0, numero = 0;
        bool aberto = false;
        for (std::size_t t = 0; t < som.quadros(); ++t) {
            if (!som.silencio[t]) {
                if (!aberto && quieto >= pausa) { aberto = true; inicio = t; }
                quieto = 0;
                continue;
            }
            if (++quieto != pausa || !aberto) continue;
            aberto = false;
            const std::size_t fim = t + 1 - pausa;
            if (fim - inicio > 200) continue; // mais de 2 s: não é uma palavra sozinha
            const std::size_t de = inicio - std::min(inicio, margem), ate = fim + margem;
            ++numero;
            std::printf("T\t%s\t%zu\t%zu\t%zu\n", argv[a], numero, inicio, fim - inicio);
            for (std::size_t i = 0; i < palavras.size(); ++i) {
                const auto& p = palavras[i];
                const auto m = medir(p.rede, p.pontas, som, de, ate, E);
                if (!m.valida) continue;
                const std::vector<float> x(som.x.begin() + static_cast<std::ptrdiff_t>(m.de * D), som.x.begin() + static_cast<std::ptrdiff_t>(m.ate * D));
                float dtw = 3, soma = 0;
                for (const auto& b : p.x) {
                    const float d = std::min(3.0F, distancia_dtw(x, b, D));
                    dtw = std::min(dtw, d);
                    soma += d;
                }
                float relativa = 0, pior_relativa = 0;
                for (const auto& [no, nota] : m.sons) {
                    const auto s = p.sons.find(no);
                    const float d = nota - (s == p.sons.end() ? p.media : s->second.first / static_cast<float>(s->second.second));
                    relativa += d / static_cast<float>(m.sons.size());
                    pior_relativa = std::min(pior_relativa, d);
                }
                std::printf("P\t%s\t%zu\t%zu\t%.4f\t%.4f\t%.4f\t%.4f\t%.4f\t%.4f\t%.4f\t%.4f\t%zu\t%zu\t%.4f\t%.4f\n", argv[a], numero, i + 1, m.folga, m.media, m.pior,
                            m.rival, dtw, p.x.empty() ? 3.0F : soma / static_cast<float>(p.x.size()), relativa, pior_relativa, m.sons.size(), m.ate - m.de,
                            perto(em_sons(som, m.de, m.ate, E / 3), p.sons_x, E / 3, nullptr), perto(sem_media(x, D), p.x_sem_media, D, nullptr));
            }
        }
    }
    return 0;
}
