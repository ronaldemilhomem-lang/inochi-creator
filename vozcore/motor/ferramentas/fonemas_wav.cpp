// Reconhece os fonemas de arquivos WAV (PCM de 16 bits, mono, 16 kHz) e escreve
// um CSV. Usa o mesmo caminho da captura ao vivo.
// Uso: fonemas_wav modelo.vzf [--sequencia X] [--troca X] [--sem-voz X]
//      [--adaptar exemplos.txt] [--continuo] arquivo.wav...
// --continuo: arquivos seguidos da mesma pasta são uma captura só.
// exemplos.txt: texto<TAB>arquivo.wav<TAB>primeiro quadro<TAB>quadros, por linha.
#include "passar.hpp"

#include <cstdio>
#include <cstdlib>
#include <sstream>

using namespace vozcore;

int main(int argc, char** argv) {
    if (argc < 3) return 2;
    auto modelo = ModeloFonetico::carregar(argv[1]);
    if (!modelo) {
        std::fprintf(stderr, "Modelo inválido: %s\n", argv[1]);
        return 1;
    }
    std::optional<Reconhecedor> r(modelo);
    bool continuo = false;
    std::string anterior;
    std::puts("arquivo,fonema,inicio,duracao,confianca,alternativa");
    for (int a = 2; a < argc; ++a) {
        const std::string opcao = argv[a];
        if (opcao == "--continuo") {
            continuo = true;
            continue;
        }
        if (opcao.starts_with("--") && a + 1 < argc) {
            const char* valor = argv[++a];
            if (opcao == "--sequencia") r->peso_da_sequencia = std::strtof(valor, nullptr);
            else if (opcao == "--troca") r->custo_de_troca = std::strtof(valor, nullptr);
            else if (opcao == "--sem-voz") r->custo_sem_voz = std::strtof(valor, nullptr);
            else if (opcao == "--adaptar") {
                std::ifstream lista(valor);
                std::string linha;
                std::vector<Exemplo> exemplos;
                while (std::getline(lista, linha)) {
                    std::istringstream campos(linha);
                    std::string texto;
                    std::getline(campos, texto, '\t');
                    std::vector<Amostra> amostras;
                    if (!ler_amostras(campos, *r, modelo->lado, amostras)) return 1;
                    for (auto& x : amostras) exemplos.push_back({texto, std::move(x)});
                }
                modelo = modelo->adaptar(exemplos);
                r.emplace(modelo);
            } else return 2;
            continue;
        }
        const auto escrever = [&](const std::optional<FonemaOuvido>& f) {
            if (f) std::printf("%s,%s,%llu,%u,%.4f,%s\n", argv[a], fonemas[f->fonema].nome,
                               static_cast<unsigned long long>(f->inicio), f->duracao, f->confianca, fonemas[f->alternativa].nome);
        };
        const bool continua = continuo && pasta(opcao) == anterior;
        anterior = pasta(opcao);
        if (!passar(opcao, *r, escrever, continua)) {
            std::fprintf(stderr, "Não consegui usar %s\n", argv[a]);
            return 1;
        }
        const auto media = r->media();
        const auto vistos = r->vistos();
        escrever(r->encerrar());
        r->usar_media(media, vistos);
    }
    return 0;
}
