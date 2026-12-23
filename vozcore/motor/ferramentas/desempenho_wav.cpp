// Mede o tempo de processador do motor com gravações de verdade (WAV PCM de 16
// bits, mono), entregues em pedaços de 10 ms, como faz o microfone.
// Uso: desempenho_wav modelo.vzf palavras.txt [--filtro N] [--palavras N] arquivo.wav...
#include "vozcore/vozcore.h"
#include "wav.hpp"

#include <algorithm>
#include <chrono>
#include <cstdint>
#include <cstdio>
#include <cstdlib>
#include <cstring>
#include <fstream>
#include <string>
#include <vector>

int main(int argc, char** argv) {
    std::uint32_t filtro = VZ_FILTRO_GRAVES;
    std::uint32_t quantas = 30;
    std::vector<const char*> arquivos;
    if (argc < 4) return 2;
    for (int i = 3; i < argc; ++i) {
        if (std::strcmp(argv[i], "--filtro") == 0 && i + 1 < argc) filtro = static_cast<std::uint32_t>(std::atoi(argv[++i]));
        else if (std::strcmp(argv[i], "--palavras") == 0 && i + 1 < argc) quantas = static_cast<std::uint32_t>(std::atoi(argv[++i]));
        else arquivos.push_back(argv[i]);
    }
    vz_motor* motor = nullptr;
    if (vz_criar(16000, &motor) != VZ_OK || vz_carregar_modelo(motor, argv[1]) != VZ_OK) return 1;
    vz_definir_filtro(motor, filtro);
    std::ifstream lista(argv[2]);
    std::string palavra;
    std::uint32_t cadastradas = 0;
    while (cadastradas < quantas && std::getline(lista, palavra))
        if (vz_cadastrar_palavra(motor, cadastradas + 1, palavra.c_str(), nullptr, nullptr, 0) == VZ_OK) ++cadastradas;

    using relogio = std::chrono::steady_clock;
    std::vector<double> us;
    std::vector<vz_quadro> q(16);
    std::vector<vz_fonema> f(16);
    std::vector<vz_palavra> p(16);
    std::uint32_t lidos = 0;
    std::uint64_t fonemas = 0;
    std::uint64_t ouvidas = 0;
    for (const char* arquivo : arquivos) {
        std::vector<float> x;
        std::uint32_t taxa = 0;
        if (!ler_wav(arquivo, x, taxa) || taxa != 16000) return 1;
        for (std::size_t i = 0; i + 160 <= x.size(); i += 160) {
            const auto antes = relogio::now();
            vz_alimentar(motor, x.data() + i, 160);
            vz_processar(motor, nullptr);
            us.push_back(std::chrono::duration<double, std::micro>(relogio::now() - antes).count());
            vz_ler_quadros(motor, q.data(), 16, &lidos);
            vz_ler_fonemas(motor, f.data(), 16, &lidos);
            fonemas += lidos;
            vz_ler_palavras(motor, p.data(), 16, &lidos);
            ouvidas += lidos;
        }
    }
    vz_destruir(motor);
    if (us.empty()) return 1;
    double soma = 0;
    for (const double v : us) soma += v;
    std::sort(us.begin(), us.end());
    const auto em = [&](double parte) { return us[static_cast<std::size_t>(parte * static_cast<double>(us.size() - 1))]; };
    std::printf("%.1f s de som, %u palavras, filtro %u\n", static_cast<double>(us.size()) / 100, cadastradas, filtro);
    std::printf("por quadro de 10 ms: media %.0f us, mediana %.0f, 99%% %.0f, maior %.0f\n",
                soma / static_cast<double>(us.size()), em(0.5), em(0.99), us.back());
    std::printf("uso de um nucleo: %.2f%%\n", soma / static_cast<double>(us.size()) / 100);
    std::printf("reconhecidos: %llu fonemas, %llu palavras\n", static_cast<unsigned long long>(fonemas), static_cast<unsigned long long>(ouvidas));
    return 0;
}
