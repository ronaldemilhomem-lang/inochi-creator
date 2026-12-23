// Entradas estragadas de propósito, sorteadas com semente fixa. O que se confere é que nada
// trava, estoura a memória ou sai do lugar; por isso valem mais com o ASan e o UBSan ligados.
//   testes_invasao [rodadas] [semente]
#include "conferir.hpp"
#include "vozcore/vozcore.h"

#include <algorithm>
#include <cstdlib>
#include <cstring>
#include <filesystem>
#include <fstream>
#include <iterator>
#include <limits>
#include <random>
#include <string>

namespace {

std::mt19937 sorte;

std::size_t ate(std::size_t n) { return n == 0 ? 0 : sorte() % n; }

float numero_estranho() {
    constexpr float estranhos[] = {0, -0.0F, 1, -1, 1e-40F, 1e4F, 1e30F, -3e38F, std::numeric_limits<float>::infinity(),
                                   -std::numeric_limits<float>::infinity(), std::numeric_limits<float>::quiet_NaN()};
    if (ate(4) == 0) return estranhos[ate(std::size(estranhos))];
    return std::uniform_real_distribution<float>(-1, 1)(sorte);
}

std::vector<float> numeros(std::size_t n) {
    std::vector<float> v(n);
    const bool limpo = ate(2) == 0;
    for (auto& x : v) x = limpo ? std::uniform_real_distribution<float>(-1, 1)(sorte) : numero_estranho();
    return v;
}

std::string texto(std::size_t maior) {
    static const char* const pedacos[] = {"/a/", "/s/", "/xx/", "//", "/", ",", " ", ",,", "ã", "ç", "ê", "nh", "que", "a", "r", "\xC3", "\xFF", "x", "ss", "\n"};
    std::string s;
    while (s.size() < maior && ate(12) != 0) s += pedacos[ate(std::size(pedacos))];
    if (ate(20) == 0)
        for (int i = 0; i < 12; ++i) s += s.substr(0, 20'000); // muito maior que qualquer palavra
    return s;
}

void modelos_estragados(int rodadas) {
    std::ifstream f(MODELO, std::ios::binary);
    const std::vector<char> bom((std::istreambuf_iterator<char>(f)), {});
    CONFERIR(bom.size() > 1000);
    const auto lugar = (std::filesystem::temp_directory_path() / "vozcore-invasao.vzf").string();
    vz_motor* motor = nullptr;
    CONFERIR(vz_criar(16000, &motor) == VZ_OK);
    int aceitos = 0;
    for (int r = 0; r < rodadas; ++r) {
        auto b = bom;
        for (std::size_t n = 1 + ate(4); n > 0; --n) {
            // Metade das trocas cai no cabeçalho e nas primeiras tabelas, que mandam nos tamanhos.
            const auto onde = ate(ate(2) == 0 ? 256 : b.size() - 4);
            const float x = numero_estranho();
            if (ate(2) == 0) b[onde] = static_cast<char>(sorte());
            else std::memcpy(b.data() + onde / 4 * 4, &x, 4);
        }
        if (ate(4) == 0) b.resize(ate(b.size()));
        std::ofstream(lugar, std::ios::binary).write(b.data(), static_cast<std::streamsize>(b.size()));
        if (vz_carregar_modelo(motor, lugar.c_str()) != VZ_OK) continue;
        ++aceitos; // um número trocado por outro possível não tem como ser visto; mas precisa rodar
        const auto som = numeros(3200);
        CONFERIR(vz_cadastrar_palavra(motor, 1, "casa", nullptr, nullptr, 0) == VZ_OK);
        CONFERIR(vz_alimentar(motor, som.data(), static_cast<uint32_t>(som.size())) == VZ_OK);
        vz_processar(motor, nullptr);
    }
    std::printf("Modelos estragados: %d de %d ainda abriram e rodaram\n", aceitos, rodadas);
    vz_destruir(motor);
    std::remove(lugar.c_str());
}

void chamadas_ao_acaso(int rodadas) {
    vz_motor* motor = nullptr;
    CONFERIR(vz_criar(static_cast<uint32_t>(8000 + ate(184'001)), &motor) == VZ_OK);
    CONFERIR(vz_carregar_modelo(motor, MODELO) == VZ_OK);
    std::vector<vz_quadro> quadros(64);
    uint32_t n = 0;
    const auto saida_inteira = [&] {
        while (vz_ler_quadros(motor, quadros.data(), 64, &n) == VZ_OK)
            for (uint32_t i = 0; i < n; ++i)
                CONFERIR(std::isfinite(quadros[i].rms_dbfs) && std::isfinite(quadros[i].f0_hz) && std::isfinite(quadros[i].centroide_hz) &&
                         quadros[i].fonema < vz_total_de_fonemas());
        vz_palavra p[4];
        while (vz_ler_palavras(motor, p, 4, &n) == VZ_OK)
            for (uint32_t i = 0; i < n; ++i) CONFERIR(p[i].confianca >= 0 && p[i].confianca <= 1);
    };
    for (int r = 0; r < rodadas; ++r) {
        switch (ate(9)) {
        case 0: vz_definir_sensibilidade(motor, 50 * numero_estranho()); break;
        case 1: vz_definir_filtro(motor, static_cast<uint32_t>(ate(5))); break;
        case 2: vz_definir_rigor_da_voz(motor, static_cast<uint32_t>(ate(5))); break;
        case 3: {
            const auto som = numeros(ate(20'000));
            vz_alimentar(motor, som.data(), static_cast<uint32_t>(som.size()));
            vz_processar(motor, nullptr);
            saida_inteira();
            break;
        }
        case 4: {
            const uint32_t tamanhos[] = {static_cast<uint32_t>(13 * ate(200)), static_cast<uint32_t>(ate(500))};
            const auto a = numeros(tamanhos[0] + tamanhos[1]);
            vz_cadastrar_palavra(motor, static_cast<uint32_t>(ate(6)), texto(200).c_str(), a.data(), tamanhos, static_cast<uint32_t>(ate(3)));
            break;
        }
        case 5: {
            const auto a = numeros(13 * ate(300) + ate(2));
            const auto b = numeros(13 * ate(300));
            vz_conferencia c;
            float distancia = 0;
            vz_conferir_amostra(motor, nullptr, 0, texto(60).c_str(), a.data(), static_cast<uint32_t>(a.size()), &c);
            vz_comparar_amostras(motor, a.data(), static_cast<uint32_t>(a.size()), b.data(), static_cast<uint32_t>(b.size()), &distancia);
            break;
        }
        case 6: {
            const auto som = numeros(ate(40'000));
            std::vector<float> amostra(ate(2) == 0 ? 10 : 40'000);
            vz_qualidade q;
            vz_avaliar_gravacao(motor, som.data(), static_cast<uint32_t>(som.size()), static_cast<uint32_t>(ate(2)), &q, amostra.data(),
                                static_cast<uint32_t>(amostra.size()), &n);
            break;
        }
        case 7: {
            char saida[32];
            vz_pronunciar(texto(300).c_str(), saida, static_cast<uint32_t>(1 + ate(sizeof saida)));
            CONFERIR(std::memchr(saida, 0, sizeof saida) != nullptr);
            break;
        }
        default: {
            const auto p = texto(100);
            const char* const pronuncias[] = {p.c_str()};
            const uint32_t tamanho = static_cast<uint32_t>(13 * (1 + ate(100)));
            const auto a = numeros(tamanho);
            if (vz_adaptar(motor, pronuncias, a.data(), &tamanho, 1) != VZ_OK) break;
            vz_ler_adaptacao(motor, nullptr, 0, &n);
            std::vector<float> medias(n);
            CONFERIR(vz_ler_adaptacao(motor, medias.data(), n, &n) == VZ_OK);
            CONFERIR(std::all_of(medias.begin(), medias.end(), [](float v) { return std::isfinite(v); }));
            break;
        }
        }
    }
    vz_destruir(motor);
}

} // namespace

int main(int argc, char** argv) {
    const int rodadas = argc > 1 ? std::atoi(argv[1]) : 400;
    sorte.seed(argc > 2 ? static_cast<unsigned>(std::atoi(argv[2])) : 1);
    modelos_estragados(rodadas);
    for (int i = 0; i < 4; ++i) chamadas_ao_acaso(rodadas);
    std::printf(falhas == 0 ? "Invasão: nada travou nem saiu do lugar\n" : "Invasão: %d falhas\n", falhas);
    return falhas == 0 ? 0 : 1;
}
