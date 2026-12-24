#include "conferir.hpp"
#include "motor.hpp"

#include <algorithm>
#include <cstdio>
#include <filesystem>
#include <fstream>
#include <iterator>
#include <random>
#include <string>

namespace {

using namespace vozcore;

std::string dizer(const char* palavra) {
    std::string s;
    for (const auto& p : fonemas_da_palavra(palavra))
        for (const auto f : p.front()) s += (s.empty() ? "" : " ") + std::string(fonemas[f].nome);
    return s;
}

void letras_nao_sao_fonemas() {
    // A mesma letra com sons diferentes.
    CONFERIR(dizer("sapo") == "s a p u" && dizer("casa") == "k a z a");
    CONFERIR(dizer("exame") == "e z an m i" && dizer("xale") == "ch a l i");
    CONFERIR(dizer("gato") == "g a t u" && dizer("gente") == "j en tch i");
    CONFERIR(dizer("rato") == "rr a t u" && dizer("caro") == "k a r u" && dizer("carro") == "k a rr u");
    // Letras diferentes com o mesmo som.
    CONFERIR(dizer("chá") == dizer("xá") && dizer("cinto") == dizer("sinto"));
    // Letras mudas, dígrafos, nasais e a tônica que muda a vogal.
    CONFERIR(dizer("hora") == "oh r a" && dizer("queijo") == "k e y j u" && dizer("água") == "a g w a");
    CONFERIR(dizer("pão") == "p an w" && dizer("mãe") == "m an y" && dizer("campo") == "k an p u");
    CONFERIR(dizer("avó") == "a v oh" && dizer("avô") == "a v o");
    CONFERIR(dizer("ÁGUA") == dizer("água") && fonemas_da_palavra("123").empty());
}

void modelo_estragado_eh_recusado() {
    CONFERIR(ModeloFonetico::carregar("nao-existe.vzf") == nullptr);
    std::ifstream f(MODELO, std::ios::binary);
    std::vector<char> b((std::istreambuf_iterator<char>(f)), {});
    CONFERIR(b.size() > 1000);
    const auto temporario = (std::filesystem::temp_directory_path() / "vozcore-teste.vzf").string();
    const auto tentar = [&](std::vector<char> x) {
        std::ofstream(temporario, std::ios::binary).write(x.data(), static_cast<std::streamsize>(x.size()));
        return ModeloFonetico::carregar(temporario) != nullptr;
    };
    CONFERIR(tentar(b));
    CONFERIR(!tentar({b.begin(), b.end() - 100}));
    auto maior = b;
    maior.push_back(0);
    CONFERIR(!tentar(maior));
    auto outro = b;
    outro[4] = 99; // número de fonemas
    CONFERIR(!tentar(outro));
    std::remove(temporario.c_str());
}

void silencio_e_ruido_nao_viram_fala() {
    const auto modelo = ModeloFonetico::carregar(MODELO);
    CONFERIR(modelo != nullptr);
    if (!modelo) return;
    Motor motor;
    motor.usar_modelo(modelo);
    Entrada entrada(motor, 16000);
    std::mt19937 sorteio(1);
    std::normal_distribution<float> d(0, 0.001F);
    std::vector<float> x(16000);
    for (float& v : x) v = d(sorteio);
    for (int s = 0; s < 5; ++s) {
        entrada.escrever(x, 0);
        motor.processar();
    }
    std::vector<vz_fonema> f(1024);
    f.resize(motor.sons.ler_ate(f));
    const auto aceitos = std::count_if(f.begin(), f.end(), [](const vz_fonema& s) { return s.rejeitado == 0; });
    CONFERIR(aceitos == 0);
    std::vector<vz_quadro> q(1024);
    q.resize(motor.quadros.ler_ate(q));
    CONFERIR(q.size() == 500);
}

} // namespace

void testes_fonemas() {
    letras_nao_sao_fonemas();
    modelo_estragado_eh_recusado();
    silencio_e_ruido_nao_viram_fala();
}
