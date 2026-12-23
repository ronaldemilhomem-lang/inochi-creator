// Confere gravações como no cadastro de amostras e mede o tempo da adaptação.
// Uso: gravacoes_wav modelo.vzf lista.txt   (linhas: texto<TAB>arquivo.wav)
#include "gravacao.hpp"
#include "wav.hpp"

#include <chrono>
#include <cstdio>
#include <fstream>

using namespace vozcore;

int main(int argc, char** argv) {
    if (argc != 3) return 2;
    const auto modelo = ModeloFonetico::carregar(argv[1]);
    std::ifstream lista(argv[2]);
    if (!modelo || !lista) return 1;
    std::vector<Exemplo> exemplos;
    std::puts("arquivo,problemas,inicio_ms,duracao_ms,voz_dbfs,acima_do_ruido_db");
    for (std::string texto, arquivo; std::getline(lista, texto, '\t') && std::getline(lista, arquivo);) {
        std::vector<float> x;
        std::uint32_t taxa = 0;
        if (!ler_wav(arquivo, x, taxa) || taxa != VZ_TAXA_INTERNA) return 1;
        Amostra a;
        const auto q = avaliar_gravacao(modelo, x, fonemas_da_palavra(texto).size() < 4, {}, 0, a);
        std::printf("%s,%u,%u,%u,%.1f,%.1f\n", arquivo.c_str(), q.problemas, q.inicio_ms, q.duracao_ms, q.voz_dbfs,
                    q.acima_do_ruido_db);
        if (!a.empty()) exemplos.push_back({texto, std::move(a)});
    }
    const auto antes = std::chrono::steady_clock::now();
    modelo->adaptar(exemplos);
    const std::chrono::duration<double, std::milli> tempo = std::chrono::steady_clock::now() - antes;
    std::fprintf(stderr, "Adaptação com %zu amostras: %.0f ms\n", exemplos.size(), tempo.count());
    return 0;
}
