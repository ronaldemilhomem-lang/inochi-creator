#pragma once

#include <cstdint>
#include <cstring>
#include <fstream>
#include <iterator>
#include <string>
#include <vector>

// Lê um WAV PCM de 16 bits, mono.
inline bool ler_wav(const std::string& caminho, std::vector<float>& amostras, std::uint32_t& taxa) {
    std::ifstream f(caminho, std::ios::binary);
    const std::vector<char> b((std::istreambuf_iterator<char>(f)), {});
    if (b.size() < 12 || std::memcmp(b.data(), "RIFF", 4) != 0 || std::memcmp(b.data() + 8, "WAVE", 4) != 0)
        return false;
    bool formato = false;
    for (std::size_t i = 12; i + 8 <= b.size();) {
        std::uint32_t n;
        std::memcpy(&n, b.data() + i + 4, 4);
        const char* d = b.data() + i + 8;
        const std::size_t resto = b.size() - i - 8;
        if (std::memcmp(b.data() + i, "fmt ", 4) == 0 && n >= 16 && n <= resto) {
            std::uint16_t tipo, canais, bits;
            std::memcpy(&tipo, d, 2);
            std::memcpy(&canais, d + 2, 2);
            std::memcpy(&taxa, d + 4, 4);
            std::memcpy(&bits, d + 14, 2);
            formato = tipo == 1 && canais == 1 && bits == 16;
        } else if (std::memcmp(b.data() + i, "data", 4) == 0) {
            const std::size_t bytes = n < resto ? n : resto;
            amostras.resize(bytes / 2);
            for (std::size_t k = 0; k < amostras.size(); ++k) {
                std::int16_t v;
                std::memcpy(&v, d + 2 * k, 2);
                amostras[k] = v / 32768.0F;
            }
            return formato;
        }
        if (n > resto) break;
        i += 8 + n + (n & 1);
    }
    return false;
}
