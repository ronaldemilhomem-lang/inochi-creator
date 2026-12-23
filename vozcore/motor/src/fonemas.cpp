#include "fonemas.hpp"

#include <algorithm>
#include <initializer_list>

namespace vozcore {
namespace {

std::uint8_t indice(std::string_view nome) {
    const auto it = std::find_if(fonemas.begin(), fonemas.end(), [&](const Fonema& f) { return nome == f.nome; });
    return static_cast<std::uint8_t>(it - fonemas.begin());
}

// "s|ch" são duas formas; "k s" são dois sons seguidos; "r|" pode sumir.
Posicao ler(std::string_view texto) {
    Posicao p;
    for (;;) {
        const auto barra = texto.find('|');
        auto forma = texto.substr(0, barra);
        Pronuncia sons;
        while (!forma.empty()) {
            const auto espaco = forma.find(' ');
            sons.push_back(indice(forma.substr(0, espaco)));
            forma = espaco == std::string_view::npos ? std::string_view{} : forma.substr(espaco + 1);
        }
        p.push_back(std::move(sons));
        if (barra == std::string_view::npos) return p;
        texto = texto.substr(barra + 1);
    }
}

struct Letra {
    char base;   // sem acento; 'S' para ç
    char acento; // 0, '\'' agudo, '^' circunflexo, '~' til
};

std::vector<Letra> ler_letras(std::string_view s) {
    std::vector<Letra> saida;
    for (std::size_t i = 0; i < s.size(); ++i) {
        const auto c = static_cast<unsigned char>(s[i]);
        if (c >= 'a' && c <= 'z') saida.push_back({static_cast<char>(c), 0});
        else if (c >= 'A' && c <= 'Z') saida.push_back({static_cast<char>(c + 32), 0});
        else if (c == 0xC3 && i + 1 < s.size()) {
            auto d = static_cast<unsigned char>(s[++i]);
            if (d >= 0x80 && d <= 0x9E) d = static_cast<unsigned char>(d + 0x20); // maiúscula
            switch (d) {
            case 0xA0: case 0xA1: saida.push_back({'a', d == 0xA1 ? '\'' : '\0'}); break;
            case 0xA2: saida.push_back({'a', '^'}); break;
            case 0xA3: saida.push_back({'a', '~'}); break;
            case 0xA7: saida.push_back({'S', 0}); break;
            case 0xA9: saida.push_back({'e', '\''}); break;
            case 0xAA: saida.push_back({'e', '^'}); break;
            case 0xAD: saida.push_back({'i', '\''}); break;
            case 0xB3: saida.push_back({'o', '\''}); break;
            case 0xB4: saida.push_back({'o', '^'}); break;
            case 0xB5: saida.push_back({'o', '~'}); break;
            case 0xBA: saida.push_back({'u', '\''}); break;
            case 0xBC: saida.push_back({'u', 0}); break;
            default: break;
            }
        }
    }
    return saida;
}

bool eh_vogal(char c) { return c == 'a' || c == 'e' || c == 'i' || c == 'o' || c == 'u' || c == 'y'; }
bool em(char c, std::string_view lista) { return c != 0 && lista.find(c) != std::string_view::npos; }

} // namespace

std::vector<Posicao> fonemas_da_palavra(std::string_view palavra) {
    const auto l = ler_letras(palavra);
    const auto n = static_cast<int>(l.size());
    const auto b = [&](int i) { return i >= 0 && i < n ? l[static_cast<std::size_t>(i)].base : '\0'; };
    const auto ac = [&](int i) { return i >= 0 && i < n ? l[static_cast<std::size_t>(i)].acento : '\0'; };
    const auto vogal = [&](int i) { return eh_vogal(b(i)); };
    // i ou u sem acento, logo depois de outra vogal: "pai", "mau". Antes de nh, "ainha" é hiato.
    const auto semivogal = [&](int i) {
        return em(b(i), "iuy") && ac(i) == 0 && vogal(i - 1) && !(b(i - 1) == b(i)) && !(b(i + 1) == 'n' && b(i + 2) == 'h') &&
               !(b(i - 1) == 'u' && em(b(i - 2), "qg")) && !(em(b(i - 1), "iu") && ac(i - 1) == 0 && vogal(i - 2));
    };
    const auto u_mudo = [&](int i) { return b(i) == 'u' && ac(i) == 0 && em(b(i - 1), "qg") && vogal(i + 1); };
    const auto nucleo = [&](int i) { return vogal(i) && !semivogal(i) && !u_mudo(i); };

    // Sílaba tônica: o acento manda; sem ele, vale a regra da terminação.
    int tonica = -1;
    for (int i = 0; i < n; ++i)
        if (em(ac(i), "'^")) tonica = i;
    for (int i = 0; i < n && tonica < 0; ++i)
        if (ac(i) == '~') tonica = i;
    if (tonica < 0) {
        std::vector<int> nucleos;
        for (int i = 0; i < n; ++i)
            if (nucleo(i)) nucleos.push_back(i);
        const char f = b(n - 1);
        const bool grave = (em(f, "aeo") && nucleo(n - 1)) || (f == 's' && em(b(n - 2), "aeo") && nucleo(n - 2)) ||
                           (f == 'm' && em(b(n - 2), "ae")) || (f == 's' && b(n - 2) == 'n' && b(n - 3) == 'e');
        if (!nucleos.empty()) tonica = grave && nucleos.size() > 1 ? nucleos[nucleos.size() - 2] : nucleos.back();
        // "de", "que", "os", "se": palavrinhas átonas, ditas junto da seguinte.
        if (nucleos.size() == 1 && grave && em(b(tonica), "eo") && n <= 4) tonica = -1;
    }

    std::vector<Posicao> s;
    const auto por = [&](std::string_view t) { s.push_back(ler(t)); };
    const auto sonora = [&](int i) { return em(b(i), "bdgvzjlmnr"); };

    for (int i = 0; i < n; ++i) {
        const char c = b(i);
        const char d = b(i + 1);
        const bool fim = i == n - 1;
        // Consoante de fechamento: nada depois, ou outra consoante.
        const bool fecha = fim || !vogal(i + 1);
        const bool antes_de_ei = em(d, "eiy");
        if (vogal(i)) {
            if (u_mudo(i)) {
                if (b(i - 1) == 'q') por(em(d, "ei") ? "|w" : "w");
                else por(em(d, "ei") ? "|w" : "w");
                continue;
            }
            if (semivogal(i)) {
                if (c == 'u' && b(i - 1) == 'o') por("|w");           // "ouro" costuma soar "oro"
                else if (c == 'i' && b(i - 1) == 'e') por("y|");      // "queijo"
                else por(c == 'u' ? "w" : "y");
                continue;
            }
            const bool forte = i == tonica;
            const bool nasal_fechada = em(d, "mn") && b(i + 2) != 'h' && !vogal(i + 2);
            // Terminações em que a nasal vira ditongo.
            if (nasal_fechada && i + 2 == n && d == 'm' && c == 'a') { por("an"); por("w|"); ++i; continue; }
            if (nasal_fechada && c == 'e' && ((i + 2 == n && d == 'm') || (i + 3 == n && b(i + 2) == 's'))) {
                por("en"); por("y|"); ++i; continue;
            }
            if (nasal_fechada || ac(i) == '~') {
                por(c == 'a' ? "an" : c == 'e' ? "en" : c == 'o' ? "on" : c == 'u' ? "un" : "in");
                if (ac(i) == '~' && em(d, "oe")) { por(d == 'o' ? "w" : "y"); ++i; continue; }
                if (nasal_fechada) {
                    // Antes de outra consoante sobra, às vezes, um resto de m ou n.
                    if (i + 2 < n) por(em(b(i + 2), "pb") ? "|m" : "|n");
                    ++i;
                }
                continue;
            }
            const bool antes_de_nasal = em(d, "mn");
            const bool ultima = i + 1 == n || (i + 2 == n && d == 's');
            if (c == 'a') por(antes_de_nasal && forte ? "an|a" : "a");
            else if (c == 'i' || c == 'y') por(!forte && vogal(i + 1) ? "i|y" : antes_de_nasal && forte ? "i|in" : "i");
            else if (c == 'u') por(!forte && vogal(i + 1) ? "u|w" : antes_de_nasal && forte ? "u|un" : "u");
            else {
                const bool e = c == 'e';
                if (ac(i) == '\'') por(e ? "eh" : "oh");
                else if (ac(i) == '^') por(e ? "e" : "o");
                else if (forte && semivogal(i + 1)) por(e ? "e|eh" : "o|oh");
                else if (forte && antes_de_nasal) por(e ? "e|en" : "o|on");
                else if (forte) por(e ? "eh|e" : "oh|o");
                else if (ultima && tonica < 0) por(e ? "i|e" : "u|o");
                else if (ultima) por(e ? "i|" : "u|"); // a vogal final átona às vezes nem se ouve
                else por(e ? "e|i" : "o|u");
            }
            continue;
        }
        switch (c) {
        case 'b': por("b"); break;
        case 'S': por("s"); break;
        case 'c':
            if (d == 'h') { por("ch"); ++i; }
            else if (antes_de_ei) por("s");
            else por("k");
            break;
        case 'd': case 't': {
            const bool palatal = em(d, "iy") || (d == 'e' && (i + 2 == n || (i + 3 == n && b(i + 2) == 's')) && i + 1 != tonica);
            if (palatal) por(c == 'd' ? "dj|d" : "tch|t");
            else por(c == 'd' ? "d" : "t");
            break;
        }
        case 'f': por("f"); break;
        case 'g': por(antes_de_ei ? "j" : "g"); break;
        case 'h': break; // muda; lh, nh e ch são tratados na primeira letra
        case 'j': por("j"); break;
        case 'k': por("k"); break;
        case 'q': por("k"); break;
        case 'l':
            if (d == 'h') { por("lh"); ++i; }
            else if (fecha && d != 'l') por("w");
            else if (d != 'l') por("l");
            break;
        case 'm': case 'n':
            if (c == 'n' && d == 'h') { por("nh|y"); ++i; }
            else if (!fecha || i == 0) por(c == 'm' ? "m" : "n");
            else if (d != c) por(c == 'm' ? "m|" : "n|");
            break;
        case 'p':
            if (d == 'h') { por("f"); ++i; }
            else por("p");
            break;
        case 'r':
            if (d == 'r') { por("rr"); ++i; }
            else if (i == 0 || (!vogal(i - 1) && em(b(i - 1), "nls"))) por("rr");
            else if (fim) por("rr|r|");
            else if (fecha) por("rr|r");
            else por("r");
            break;
        case 's':
            if (d == 's') { por("s"); ++i; }
            else if (d == 'h') { por("ch"); ++i; }
            else if (d == 'c' && em(b(i + 2), "ei")) { por("s"); ++i; }
            else if (d == 'S') { por("s"); ++i; }
            else if (fim) por("s|ch|z|");
            else if (fecha) por(sonora(i + 1) ? "z|j" : "s|ch");
            else por(vogal(i - 1) ? "z" : "s");
            break;
        case 'v': por("v"); break;
        case 'w': por("w|v"); break;
        case 'x':
            if (i == 1 && b(0) == 'e' && vogal(i + 1)) por("z");
            else if (d == 'c' && em(b(i + 2), "ei")) { por("s"); ++i; }
            else if (fim) por("k s");
            else if (fecha) por("s|ch");
            else por(i == 0 ? "ch" : "ch|s|k s");
            break;
        case 'z': por(fim ? "s|ch|z" : "z"); break;
        default: break;
        }
    }
    return s;
}

} // namespace vozcore
