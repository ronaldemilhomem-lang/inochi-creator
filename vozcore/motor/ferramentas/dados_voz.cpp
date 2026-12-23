// Escreve as medidas do detector de voz, quadro a quadro, para treiná-lo com o
// mesmo código do motor. Uso: dados_voz saida.bin arquivo.wav...
// saida.bin: float32, [quadros][DetectorDeVoz::n_medidas], um arquivo após o outro.
#include "nivel.hpp"
#include "tratamento.hpp"
#include "voz.hpp"
#include "wav.hpp"

#include <algorithm>
#include <cstdio>

using namespace vozcore;

int main(int argc, char** argv) {
    if (argc < 3) return 2;
    std::ofstream bin(argv[1], std::ios::binary);
    for (int a = 2; a < argc; ++a) {
        std::vector<float> x;
        std::uint32_t taxa = 0;
        if (!ler_wav(argv[a], x, taxa) || taxa != taxa_interna) {
            std::fprintf(stderr, "Não consegui usar %s\n", argv[a]);
            return 1;
        }
        FiltroDeGraves graves;
        DetectorDeVoz voz;
        for (std::size_t i = 0; i + amostras_por_quadro <= x.size(); i += amostras_por_quadro) {
            Quadro q;
            std::copy_n(x.begin() + static_cast<std::ptrdiff_t>(i), q.size(), q.begin());
            graves.processar(q);
            voz.processar(q, medir_nivel(q).rms_dbfs);
            bin.write(reinterpret_cast<const char*>(voz.medidas().data()), sizeof(DetectorDeVoz::Medidas));
        }
    }
    return bin ? 0 : 1;
}
