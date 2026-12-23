// Mede o que separa uma amostra certa de uma errada: a nota de cada palavra
// recortada contra a escrita certa e contra a de outra palavra da mesma pessoa, e a
// distância entre pares de amostras.
// Uso: amostras_wav modelo.vzf lista.txt
// lista.txt: pessoa<TAB>texto<TAB>arquivo.wav<TAB>primeiro quadro<TAB>quadros
#include "palavras.hpp"
#include "passar.hpp"

#include <cstdio>
#include <sstream>

using namespace vozcore;

int main(int argc, char** argv) {
    if (argc != 3) return 2;
    const auto modelo = ModeloFonetico::carregar(argv[1]);
    std::ifstream lista(argv[2]);
    if (!modelo || !lista) return 1;
    struct Linha { std::string pessoa, texto; Amostra amostra; std::vector<float> pronta; };
    std::vector<Linha> todas;
    Reconhecedor r(modelo);
    for (std::string linha; std::getline(lista, linha);) {
        std::istringstream campos(linha);
        Linha l;
        std::getline(campos, l.pessoa, '\t');
        std::getline(campos, l.texto, '\t');
        std::vector<Amostra> a;
        if (!ler_amostras(campos, r, modelo->lado, a) || a.size() != 1) return 1;
        l.amostra = std::move(a[0]);
        l.pronta = modelo->preparar(l.amostra);
        todas.push_back(std::move(l));
    }
    std::puts("tipo,pessoa,a,b,valor");
    const auto nota = [&](const char* tipo, const Linha& l, const std::string& texto) {
        const auto n = conferir_amostra(*modelo, texto, l.amostra);
        std::printf("%s,%s,%s,%s,%.3f\n", tipo, l.pessoa.c_str(), l.texto.c_str(), texto.c_str(), n ? n->media : -9.0F);
    };
    for (std::size_t i = 0; i < todas.size(); ++i) {
        const auto& l = todas[i];
        nota("certa", l, l.texto);
        std::size_t trocas = 0;
        for (std::size_t j = i + 1; j < todas.size() && todas[j].pessoa == l.pessoa; ++j) {
            const bool igual = todas[j].texto == l.texto;
            if (!igual && ++trocas <= 3) nota("trocada", l, todas[j].texto);
            if (igual || trocas <= 3)
                std::printf("%s,%s,%s,%s,%.3f\n", igual ? "par_igual" : "par_diferente", l.pessoa.c_str(), l.texto.c_str(),
                            todas[j].texto.c_str(), distancia_dtw(l.pronta, todas[j].pronta, modelo->dimensao));
        }
    }
    return 0;
}
