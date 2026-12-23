// Reconhece os fonemas de arquivos WAV (PCM de 16 bits, mono, 16 kHz) e escreve
// um CSV. Usa o mesmo caminho da captura ao vivo.
// Uso: fonemas_wav modelo.vzf [--sequencia X] [--troca X] [--sem-voz X] arquivo.wav...
#include "analise.hpp"
#include "mfcc.hpp"
#include "nivel.hpp"
#include "reconhecedor.hpp"
#include "tratamento.hpp"
#include "wav.hpp"

#include <algorithm>
#include <cstdio>
#include <cstdlib>

using namespace vozcore;

int main(int argc, char** argv) {
    if (argc < 3) return 2;
    const auto modelo = ModeloFonetico::carregar(argv[1]);
    if (!modelo) {
        std::fprintf(stderr, "Modelo inválido: %s\n", argv[1]);
        return 1;
    }
    Reconhecedor r(modelo);
    const ExtratorMfcc mfcc;
    std::puts("arquivo,fonema,inicio,duracao,confianca,alternativa");
    for (int a = 2; a < argc; ++a) {
        if (std::strcmp(argv[a], "--sequencia") == 0 && a + 1 < argc) { r.peso_da_sequencia = std::strtof(argv[++a], nullptr); continue; }
        if (std::strcmp(argv[a], "--troca") == 0 && a + 1 < argc) { r.custo_de_troca = std::strtof(argv[++a], nullptr); continue; }
        if (std::strcmp(argv[a], "--sem-voz") == 0 && a + 1 < argc) { r.custo_sem_voz = std::strtof(argv[++a], nullptr); continue; }
        std::vector<float> x;
        std::uint32_t taxa = 0;
        if (!ler_wav(argv[a], x, taxa) || taxa != taxa_interna) {
            std::fprintf(stderr, "Não consegui usar %s\n", argv[a]);
            return 1;
        }
        const auto escrever = [&](const std::optional<FonemaOuvido>& f) {
            if (f) std::printf("%s,%s,%llu,%u,%.4f,%s\n", argv[a], fonemas[f->fonema].nome,
                               static_cast<unsigned long long>(f->inicio), f->duracao, f->confianca, fonemas[f->alternativa].nome);
        };
        FiltroDeGraves graves;
        DetectorDeVoz voz;
        Analisador analisador;
        for (std::size_t i = 0; i + amostras_por_quadro <= x.size(); i += amostras_por_quadro) {
            Quadro q;
            std::copy_n(x.begin() + static_cast<std::ptrdiff_t>(i), q.size(), q.begin());
            graves.processar(q);
            vz_quadro v{};
            const bool falando = voz.processar(q, medir_nivel(q).rms_dbfs);
            analisador.processar(q, v);
            escrever(r.processar(mfcc.extrair(analisador.potencia()), falando));
        }
        escrever(r.encerrar());
    }
    return 0;
}
