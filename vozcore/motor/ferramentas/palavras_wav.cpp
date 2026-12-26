// Procura palavras em arquivos WAV (PCM de 16 bits, mono, 16 kHz) e escreve um
// CSV com tudo o que foi achado, para medir acertos e alarmes falsos.
// Uso: palavras_wav modelo.vzf palavras.txt [--folga X] [--continuo] arquivo.wav...
// --continuo: arquivos seguidos da mesma pasta são uma captura só.
// palavras.txt: uma por linha; o número da linha, a partir de 1, é o código. Uma
// linha pode trazer amostras: texto<TAB>arquivo.wav<TAB>primeiro quadro<TAB>quadros...
#include "palavras.hpp"
#include "passar.hpp"

#include <cstdio>
#include <cstdlib>
#include <sstream>

using namespace vozcore;

int main(int argc, char** argv) {
    if (argc < 4) return 2;
    const auto modelo = ModeloFonetico::carregar(argv[1]);
    std::ifstream lista(argv[2]);
    if (!modelo || !lista) return 1;
    Vocabulario vocabulario(modelo);
    Reconhecedor r(modelo);
    std::string linha;
    for (std::uint32_t id = 1; std::getline(lista, linha); ++id) {
        std::istringstream campos(linha);
        std::string texto;
        std::getline(campos, texto, '\t');
        std::vector<Amostra> amostras;
        if (!ler_amostras(campos, r, modelo->lado, amostras)) return 1;
        if (!vocabulario.cadastrar(id, texto, amostras)) std::fprintf(stderr, "Sem som: %s\n", linha.c_str());
    }
    std::puts("arquivo,palavra,inicio,duracao,confianca,folga,media,pior,fonemas,dtw,segunda,isolada");
    bool continuo = false;
    std::string anterior;
    for (int a = 3; a < argc; ++a) {
        if (std::strcmp(argv[a], "--continuo") == 0) { continuo = true; continue; }
        if (std::strcmp(argv[a], "--folga") == 0 && a + 1 < argc) { vocabulario.folga_minima = std::strtof(argv[++a], nullptr); continue; }
        vocabulario.reiniciar();
        const auto quadro = [&](const std::optional<FonemaOuvido>&, float nivel) {
            if (!r.pontuou()) return;
            if (const auto p = vocabulario.processar(r.logs(), r.ganho(), r.em_silencio(), r.projetado(), nivel))
                std::printf("%s,%u,%llu,%u,%.4f,%.3f,%.3f,%.3f,%.0f,%.3f,%u,%d\n", argv[a], p->id,
                            static_cast<unsigned long long>(p->inicio), p->duracao, p->confianca, p->folga, p->media, p->pior,
                            p->fonemas, p->dtw, p->segunda, p->isolada ? 1 : 0);
        };
        const bool continua = continuo && pasta(argv[a]) == anterior;
        anterior = pasta(argv[a]);
        if (!passar(argv[a], r, quadro, continua)) return 1;
    }
    return 0;
}
