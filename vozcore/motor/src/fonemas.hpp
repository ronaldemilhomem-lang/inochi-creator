#pragma once

#include <array>
#include <cstdint>
#include <string>
#include <string_view>
#include <vector>

namespace vozcore {

// Fonemas do português brasileiro, em ordem fixa: o modelo treinado depende dela.
enum class Classe : std::uint8_t { silencio, vogal, vogal_nasal, semivogal, plosiva, africada, fricativa, nasal, lateral, vibrante };

inline constexpr std::array<const char*, 10> nomes_das_classes{
    "silêncio", "vogal", "vogal nasal", "semivogal", "plosiva", "africada", "fricativa", "nasal", "lateral", "vibrante"};

struct Fonema {
    const char* simbolo; // Alfabeto Fonético Internacional, em UTF-8
    const char* nome;    // só letras simples, para arquivos de treino
    Classe classe;
};

inline constexpr std::array<Fonema, 36> fonemas{{
    {"", "sil", Classe::silencio},
    {"a", "a", Classe::vogal}, {"ɛ", "eh", Classe::vogal}, {"e", "e", Classe::vogal},
    {"i", "i", Classe::vogal}, {"ɔ", "oh", Classe::vogal}, {"o", "o", Classe::vogal},
    {"u", "u", Classe::vogal},
    {"ɐ̃", "an", Classe::vogal_nasal}, {"ẽ", "en", Classe::vogal_nasal}, {"ĩ", "in", Classe::vogal_nasal},
    {"õ", "on", Classe::vogal_nasal}, {"ũ", "un", Classe::vogal_nasal},
    {"j", "y", Classe::semivogal}, {"w", "w", Classe::semivogal},
    {"p", "p", Classe::plosiva}, {"b", "b", Classe::plosiva}, {"t", "t", Classe::plosiva},
    {"d", "d", Classe::plosiva}, {"k", "k", Classe::plosiva}, {"ɡ", "g", Classe::plosiva},
    {"tʃ", "tch", Classe::africada}, {"dʒ", "dj", Classe::africada},
    {"f", "f", Classe::fricativa}, {"v", "v", Classe::fricativa}, {"s", "s", Classe::fricativa},
    {"z", "z", Classe::fricativa}, {"ʃ", "ch", Classe::fricativa}, {"ʒ", "j", Classe::fricativa},
    {"h", "rr", Classe::fricativa}, // o "r forte" de "rato"; varia muito entre regiões
    {"m", "m", Classe::nasal}, {"n", "n", Classe::nasal}, {"ɲ", "nh", Classe::nasal},
    {"l", "l", Classe::lateral}, {"ʎ", "lh", Classe::lateral},
    {"ɾ", "r", Classe::vibrante},
}};

// Uma posição da palavra e as formas em que ela costuma ser dita. A primeira é
// a mais comum; uma forma vazia significa que o som pode sumir.
using Pronuncia = std::vector<std::uint8_t>;
using Posicao = std::vector<Pronuncia>;

// Converte uma palavra escrita (UTF-8) em fonemas, por regras. A mesma letra
// pode dar sons diferentes ("casa", "sapo") e vice-versa ("xá", "chá").
std::vector<Posicao> fonemas_da_palavra(std::string_view palavra);

} // namespace vozcore
