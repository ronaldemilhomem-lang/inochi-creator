#pragma once

#include "imagem.hpp"

#include <filesystem>
#include <fstream>
#include <functional>
#include <string>
#include <vector>

// Escreve PNGs pequenos, sem compressão, para que os testes não dependam do leitor que
// está sendo testado.
namespace teste {

inline void inteiro(std::vector<std::uint8_t>& d, std::uint32_t v) {
    for (int s = 24; s >= 0; s -= 8) d.push_back(static_cast<std::uint8_t>(v >> static_cast<unsigned>(s)));
}

inline void bloco(std::vector<std::uint8_t>& saida, const char* tipo, const std::vector<std::uint8_t>& dados) {
    inteiro(saida, static_cast<std::uint32_t>(dados.size()));
    std::vector<std::uint8_t> corpo(tipo, tipo + 4);
    corpo.insert(corpo.end(), dados.begin(), dados.end());
    std::uint32_t c = 0xFFFFFFFFU;
    for (const auto b : corpo) {
        c ^= b;
        for (int k = 0; k < 8; ++k) c = (c & 1U) != 0 ? 0xEDB88320U ^ (c >> 1U) : c >> 1U;
    }
    saida.insert(saida.end(), corpo.begin(), corpo.end());
    inteiro(saida, ~c);
}

using Cor = std::function<std::uint32_t(int, int)>; // AARRGGBB, sem multiplicar

inline std::vector<std::uint8_t> png(int largura, int altura, const Cor& cor) {
    std::vector<std::uint8_t> cru;
    for (int y = 0; y < altura; ++y) {
        cru.push_back(0);
        for (int x = 0; x < largura; ++x) {
            const auto c = cor(x, y);
            for (const unsigned s : {16U, 8U, 0U, 24U}) cru.push_back(static_cast<std::uint8_t>(c >> s));
        }
    }
    std::vector<std::uint8_t> z{0x78, 0x01};
    std::uint32_t a = 1, b = 0;
    for (const auto v : cru) {
        a = (a + v) % 65521;
        b = (b + a) % 65521;
    }
    for (std::size_t i = 0; i < cru.size(); i += 65535) {
        const auto n = static_cast<std::uint32_t>(std::min<std::size_t>(65535, cru.size() - i));
        z.push_back(i + n == cru.size() ? 1 : 0);
        for (const auto v : {n & 255U, n >> 8U, ~n & 255U, ~n >> 8U & 255U}) z.push_back(static_cast<std::uint8_t>(v));
        z.insert(z.end(), cru.begin() + static_cast<std::ptrdiff_t>(i), cru.begin() + static_cast<std::ptrdiff_t>(i + n));
    }
    inteiro(z, b << 16U | a);
    std::vector<std::uint8_t> s{0x89, 'P', 'N', 'G', '\r', '\n', 0x1A, '\n'}, ihdr;
    inteiro(ihdr, static_cast<std::uint32_t>(largura));
    inteiro(ihdr, static_cast<std::uint32_t>(altura));
    for (const int v : {8, 6, 0, 0, 0}) ihdr.push_back(static_cast<std::uint8_t>(v));
    bloco(s, "IHDR", ihdr);
    bloco(s, "IDAT", z);
    bloco(s, "IEND", {});
    return s;
}

// Uma pasta com nome acentuado, que some no fim.
struct Pasta {
    std::filesystem::path p = std::filesystem::temp_directory_path() / u8"vozcore pngtube ção";
    explicit Pasta(const std::string& nome = "") {
        p += nome;
        std::filesystem::create_directories(p);
    }
    ~Pasta() {
        std::error_code e;
        std::filesystem::remove_all(p, e);
    }
    Pasta(const Pasta&) = delete;
    Pasta& operator=(const Pasta&) = delete;

    std::string salvar(const char* nome, const std::vector<std::uint8_t>& dados) const {
        const auto c = p / nome;
        std::ofstream(c, std::ios::binary).write(reinterpret_cast<const char*>(dados.data()), static_cast<std::streamsize>(dados.size()));
        const auto u = c.generic_u8string();
        return {u.begin(), u.end()};
    }
};

} // namespace teste
