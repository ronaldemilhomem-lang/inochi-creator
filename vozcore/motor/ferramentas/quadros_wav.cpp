// Passa arquivos WAV (PCM de 16 bits, mono) pelo motor e escreve um CSV por
// quadro. Serve para validar o motor com gravações de verdade.
// Uso: quadros_wav [--filtro N] [--rigor N] arquivo.wav...
#include "vozcore/vozcore.h"
#include "wav.hpp"

#include <cstdint>
#include <cstdio>
#include <cstdlib>
#include <cstring>
#include <vector>

int main(int argc, char** argv) {
    std::uint32_t filtro = VZ_FILTRO_GRAVES;
    std::uint32_t rigor = 2;
    std::vector<const char*> arquivos;
    for (int i = 1; i < argc; ++i) {
        if (std::strcmp(argv[i], "--filtro") == 0 && i + 1 < argc) filtro = static_cast<std::uint32_t>(std::atoi(argv[++i]));
        else if (std::strcmp(argv[i], "--rigor") == 0 && i + 1 < argc) rigor = static_cast<std::uint32_t>(std::atoi(argv[++i]));
        else arquivos.push_back(argv[i]);
    }
    std::puts("arquivo,quadro,rms,pico,saturacao,voz,f0,periodicidade,hnr,f1,f2,f3,centroide,entonacao,inclinacao,som,duracao");
    for (const char* arquivo : arquivos) {
        std::vector<float> x;
        std::uint32_t taxa = 0;
        vz_motor* motor = nullptr;
        if (!ler_wav(arquivo, x, taxa) || vz_criar(taxa, &motor) != VZ_OK) {
            std::fprintf(stderr, "Não consegui ler %s (use WAV PCM de 16 bits, mono)\n", arquivo);
            return 1;
        }
        vz_definir_filtro(motor, filtro);
        vz_definir_rigor_da_voz(motor, rigor);
        std::vector<vz_quadro> q(256);
        for (std::size_t i = 0; i < x.size(); i += taxa / 10) {
            const std::size_t n = x.size() - i < taxa / 10 ? x.size() - i : taxa / 10;
            vz_alimentar(motor, x.data() + i, static_cast<std::uint32_t>(n));
            vz_processar(motor, nullptr);
            std::uint32_t lidos = 0;
            vz_ler_quadros(motor, q.data(), 256, &lidos);
            for (std::uint32_t k = 0; k < lidos; ++k)
                std::printf("%s,%llu,%.2f,%.2f,%u,%u,%.2f,%.3f,%.1f,%.0f,%.0f,%.0f,%.0f,%u,%.1f,%u,%u\n", arquivo, static_cast<unsigned long long>(q[k].numero),
                            q[k].rms_dbfs, q[k].pico_dbfs, q[k].saturacao, q[k].voz,
                            q[k].f0_hz, q[k].periodicidade, q[k].hnr_db, q[k].formante_hz[0], q[k].formante_hz[1],
                            q[k].formante_hz[2], q[k].centroide_hz, q[k].entonacao, q[k].inclinacao_st_s, q[k].som,
                            q[k].duracao_ms);
        }
        vz_destruir(motor);
    }
    return 0;
}
