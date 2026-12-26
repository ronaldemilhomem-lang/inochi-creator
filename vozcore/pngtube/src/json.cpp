#include "json.hpp"

#include <algorithm>
#include <charconv>
#include <cmath>
#include <cstdint>

namespace pngtube {

class LeitorDeJson {
public:
    explicit LeitorDeJson(std::string_view t) : p_(t.data()), fim_(t.data() + t.size()) {}

    bool tudo(Json& saida) {
        if (!valor(saida, 0)) return false;
        espacos();
        return p_ == fim_;
    }

private:
    static constexpr int fundo = 32;
    static constexpr std::size_t maximo = 200'000; // valores no arquivo inteiro

    void espacos() {
        while (p_ != fim_ && (*p_ == ' ' || *p_ == '\n' || *p_ == '\r' || *p_ == '\t')) ++p_;
    }
    bool passar(char c) {
        espacos();
        if (p_ == fim_ || *p_ != c) return false;
        ++p_;
        return true;
    }
    bool palavra(std::string_view s) {
        if (static_cast<std::size_t>(fim_ - p_) < s.size() || std::string_view(p_, s.size()) != s) return false;
        p_ += s.size();
        return true;
    }

    bool valor(Json& v, int nivel) {
        if (nivel > fundo || ++total_ > maximo) return false;
        espacos();
        if (p_ == fim_) return false;
        switch (*p_) {
        case '{': {
            ++p_;
            v.tipo_ = Json::Tipo::objeto;
            if (passar('}')) return true;
            do {
                espacos();
                std::string nome;
                if (!texto(nome) || !passar(':')) return false;
                v.nomes_.push_back(std::move(nome));
                if (!valor(v.lista_.emplace_back(), nivel + 1)) return false;
            } while (passar(','));
            return passar('}');
        }
        case '[':
            ++p_;
            v.tipo_ = Json::Tipo::lista;
            if (passar(']')) return true;
            do {
                if (!valor(v.lista_.emplace_back(), nivel + 1)) return false;
            } while (passar(','));
            return passar(']');
        case '"':
            v.tipo_ = Json::Tipo::texto;
            return texto(v.texto_);
        case 't':
            v.tipo_ = Json::Tipo::logico;
            v.numero_ = 1;
            return palavra("true");
        case 'f':
            v.tipo_ = Json::Tipo::logico;
            return palavra("false");
        case 'n': return palavra("null");
        default: {
            v.tipo_ = Json::Tipo::numero;
            const auto [fim, erro] = std::from_chars(p_, fim_, v.numero_);
            if (erro != std::errc{} || !std::isfinite(v.numero_)) return false;
            p_ = fim;
            return true;
        }
        }
    }

    bool hexa(std::uint32_t& c) {
        if (fim_ - p_ < 4) return false;
        const auto [fim, erro] = std::from_chars(p_, p_ + 4, c, 16);
        if (erro != std::errc{} || fim != p_ + 4) return false;
        p_ = fim;
        return true;
    }

    bool texto(std::string& s) {
        if (p_ == fim_ || *p_ != '"') return false;
        ++p_;
        while (p_ != fim_ && *p_ != '"') {
            const char c = *p_++;
            if (static_cast<unsigned char>(c) < 0x20) return false;
            if (c != '\\') {
                s += c;
                continue;
            }
            if (p_ == fim_) return false;
            switch (const char e = *p_++) {
            case '"': case '\\': case '/': s += e; break;
            case 'b': s += '\b'; break;
            case 'f': s += '\f'; break;
            case 'n': s += '\n'; break;
            case 'r': s += '\r'; break;
            case 't': s += '\t'; break;
            case 'u': {
                std::uint32_t c1 = 0;
                if (!hexa(c1)) return false;
                if (c1 >= 0xD800 && c1 < 0xDC00) {
                    std::uint32_t c2 = 0;
                    if (!palavra("\\u") || !hexa(c2) || c2 < 0xDC00 || c2 > 0xDFFF) return false;
                    c1 = 0x10000 + ((c1 - 0xD800) << 10) + (c2 - 0xDC00);
                } else if (c1 >= 0xDC00 && c1 < 0xE000) {
                    return false;
                }
                utf8(s, c1);
                break;
            }
            default: return false;
            }
        }
        if (p_ == fim_) return false;
        ++p_;
        return true;
    }

    static void utf8(std::string& s, std::uint32_t c) {
        const auto por = [&](std::uint32_t b) { s += static_cast<char>(b); };
        if (c < 0x80) por(c);
        else if (c < 0x800) { por(0xC0 | c >> 6); por(0x80 | (c & 63)); }
        else if (c < 0x10000) { por(0xE0 | c >> 12); por(0x80 | (c >> 6 & 63)); por(0x80 | (c & 63)); }
        else { por(0xF0 | c >> 18); por(0x80 | (c >> 12 & 63)); por(0x80 | (c >> 6 & 63)); por(0x80 | (c & 63)); }
    }

    const char* p_;
    const char* fim_;
    std::size_t total_ = 0;
};

std::optional<Json> Json::ler(std::string_view texto) {
    Json v;
    return LeitorDeJson(texto).tudo(v) ? std::optional(std::move(v)) : std::nullopt;
}

const Json& Json::operator[](std::string_view nome) const noexcept {
    static const Json vazio;
    const auto it = std::find(nomes_.begin(), nomes_.end(), nome);
    return it == nomes_.end() ? vazio : lista_[static_cast<std::size_t>(it - nomes_.begin())];
}

float Json::numero(float padrao, float menor, float maior) const noexcept {
    return tipo_ == Tipo::numero ? static_cast<float>(std::clamp(numero_, static_cast<double>(menor), static_cast<double>(maior))) : padrao;
}

int Json::inteiro(int padrao, int menor, int maior) const noexcept {
    return tipo_ == Tipo::numero ? static_cast<int>(std::clamp(std::round(numero_), static_cast<double>(menor), static_cast<double>(maior))) : padrao;
}

} // namespace pngtube
