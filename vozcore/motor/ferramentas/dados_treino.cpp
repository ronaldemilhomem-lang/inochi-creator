// Lê pares .wav/.txt e escreve, para cada frase, os MFCC e as pronúncias
// possíveis. Usa o mesmo código do motor, para treino e uso não divergirem.
// Uso: dados_treino saida.bin saida.txt arquivo.wav...
//
// saida.bin: float32, [quadros][14] em sequência (13 MFCC e atividade vocal).
// saida.txt: por linha, arquivo, quadros e palavras; as posições são separadas
// por espaço, as formas por "|", os sons por "+" e as palavras por "/".
#include "analise.hpp"
#include "fonemas.hpp"
#include "mfcc.hpp"
#include "nivel.hpp"
#include "tratamento.hpp"
#include "voz.hpp"
#include "wav.hpp"

#include <algorithm>
#include <cstdio>
#include <sstream>

using namespace vozcore;

int main(int argc, char** argv) {
    if (argc < 4) return 2;
    std::ofstream bin(argv[1], std::ios::binary);
    std::ofstream txt(argv[2], std::ios::binary);
    const ExtratorMfcc mfcc;
    for (int a = 3; a < argc; ++a) {
        const std::string wav = argv[a];
        std::vector<float> x;
        std::uint32_t taxa = 0;
        std::ifstream texto(wav.substr(0, wav.size() - 3) + "txt");
        if (!ler_wav(wav, x, taxa) || taxa != taxa_interna || !texto) {
            std::fprintf(stderr, "Não consegui usar %s\n", wav.c_str());
            return 1;
        }
        FiltroDeGraves graves;
        DetectorDeVoz voz;
        Analisador analisador;
        std::size_t quadros = 0;
        for (std::size_t i = 0; i + amostras_por_quadro <= x.size(); i += amostras_por_quadro, ++quadros) {
            Quadro q;
            std::copy_n(x.begin() + static_cast<std::ptrdiff_t>(i), q.size(), q.begin());
            graves.processar(q);
            vz_quadro r{};
            const bool falando = voz.processar(q, medir_nivel(q).rms_dbfs);
            analisador.processar(q, r); // r.voz = 0: só o espectro interessa aqui
            const auto m = mfcc.extrair(analisador.potencia());
            bin.write(reinterpret_cast<const char*>(m.data()), sizeof(m));
            const float v = falando ? 1.0F : 0.0F;
            bin.write(reinterpret_cast<const char*>(&v), sizeof(v));
        }
        txt << wav << '\t' << quadros << '\t';
        std::string palavra;
        for (bool primeira = true; texto >> palavra; primeira = false) {
            if (!primeira) txt << " /";
            for (const auto& posicao : fonemas_da_palavra(palavra)) {
                txt << ' ';
                for (std::size_t f = 0; f < posicao.size(); ++f) {
                    if (f > 0) txt << '|';
                    for (std::size_t k = 0; k < posicao[f].size(); ++k)
                        txt << (k > 0 ? "+" : "") << fonemas[posicao[f][k]].nome;
                }
            }
        }
        txt << '\n';
    }
    return bin && txt ? 0 : 1;
}
