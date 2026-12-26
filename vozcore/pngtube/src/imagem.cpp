#include "imagem.hpp"

#include <algorithm>
#include <array>
#include <cmath>
#include <filesystem>
#include <fstream>
#include <exception>

namespace pngtube {
namespace {

constexpr auto tabela_crc = [] {
    std::array<std::uint32_t, 256> t{};
    for (std::uint32_t n = 0; n < 256; ++n) {
        std::uint32_t c = n;
        for (int k = 0; k < 8; ++k) c = (c & 1U) != 0 ? 0xEDB88320U ^ (c >> 1U) : c >> 1U;
        t[n] = c;
    }
    return t;
}();

std::uint32_t crc(std::span<const std::uint8_t> d) {
    std::uint32_t c = 0xFFFFFFFFU;
    for (const auto b : d) c = tabela_crc[(c ^ b) & 0xFFU] ^ (c >> 8U);
    return ~c;
}

std::uint32_t inteiro(std::span<const std::uint8_t> d) {
    return static_cast<std::uint32_t>(d[0]) << 24U | static_cast<std::uint32_t>(d[1]) << 16U | static_cast<std::uint32_t>(d[2]) << 8U | d[3];
}

std::uint32_t multiplicar(std::uint32_t c) {
    const std::uint32_t a = c >> 24U;
    const auto m = [&](std::uint32_t v) { return (v * a + 127) / 255; };
    return a << 24U | m(c >> 16U & 255U) << 16U | m(c >> 8U & 255U) << 8U | m(c & 255U);
}

// Uma cor de fundo vira transparência, com uma passagem suave em volta do personagem.
void tirar_cor(Pontos& i, const Imagem& imagem) {
    const float dentro = imagem.tolerancia * 441.7F; // a maior distância entre duas cores
    const float fora = dentro * 1.5F + 8;
    for (auto& c : i.p) {
        const float r = static_cast<float>(c >> 16U & 255U) - static_cast<float>(imagem.cor[0]);
        const float g = static_cast<float>(c >> 8U & 255U) - static_cast<float>(imagem.cor[1]);
        const float b = static_cast<float>(c & 255U) - static_cast<float>(imagem.cor[2]);
        const float d = std::sqrt(r * r + g * g + b * b);
        if (d >= fora) continue;
        const float k = d <= dentro ? 0 : (d - dentro) / (fora - dentro);
        c = (c & 0xFFFFFFU) | static_cast<std::uint32_t>(static_cast<float>(c >> 24U) * k) << 24U;
    }
}

Exame medir(const Pontos& i) {
    Exame e;
    e.largura = i.largura;
    e.altura = i.altura;
    int x0 = i.largura, x1 = -1, y0 = i.altura, y1 = -1;
    std::uint32_t todos = 0xFF000000U;
    for (int y = 0; y < i.altura; ++y) {
        const auto* l = i.linha(y);
        int a = 0, b = i.largura;
        while (a < b && l[a] >> 24U == 0) ++a;
        while (b > a && l[b - 1] >> 24U == 0) --b;
        for (int x = 0; x < i.largura; ++x) todos &= l[x];
        if (a == b) continue;
        x0 = std::min(x0, a);
        x1 = std::max(x1, b);
        y0 = std::min(y0, y);
        y1 = y + 1;
    }
    e.tem_transparencia = todos >> 24U != 255U;
    e.vazia = x1 < 0;
    if (!e.vazia) {
        e.x = x0;
        e.y = y0;
        e.w = x1 - x0;
        e.h = y1 - y0;
    }
    return e;
}

// Cada ponto novo é a média de quatro; fora da imagem é transparente.
Pontos metade(const Pontos& i) {
    Pontos s;
    s.largura = (i.largura + 1) / 2;
    s.altura = (i.altura + 1) / 2;
    s.p.resize(static_cast<std::size_t>(s.largura) * static_cast<std::size_t>(s.altura));
    for (int y = 0; y < s.altura; ++y) {
        const auto* l0 = i.linha(2 * y);
        const auto* l1 = 2 * y + 1 < i.altura ? i.linha(2 * y + 1) : nullptr;
        auto* d = s.linha(y);
        for (int x = 0; x < s.largura; ++x) {
            const bool ha = 2 * x + 1 < i.largura;
            const std::uint32_t c[4] = {l0[2 * x], ha ? l0[2 * x + 1] : 0, l1 ? l1[2 * x] : 0, l1 && ha ? l1[2 * x + 1] : 0};
            std::uint32_t baixo = 0x00020002U, alto = 0x00020002U; // para arredondar
            for (const auto v : c) {
                baixo += v & 0x00FF00FFU;
                alto += v >> 8U & 0x00FF00FFU;
            }
            d[x] = (baixo >> 2U & 0x00FF00FFU) | (alto >> 2U & 0x00FF00FFU) << 8U;
        }
    }
    return s;
}

Falha abrir(const std::string& caminho, Pontos& saida) {
    std::vector<std::uint8_t> dados;
    if (const auto f = ler_arquivo(caminho, dados); f != Falha::nenhuma) return f;
    int w = 0, h = 0;
    if (const auto f = conferir_png(dados, w, h); f != Falha::nenhuma) return f;
    return decodificar(dados, w, h, saida) ? Falha::nenhuma : Falha::danificada;
}

template <typename F>
Falha com_memoria(F f) {
    try {
        return f();
    } catch (const std::bad_alloc&) {
        return Falha::sem_memoria;
    } catch (const std::exception&) {
        return Falha::nao_abre;
    }
}

} // namespace

Falha ler_arquivo(const std::string& caminho, std::vector<std::uint8_t>& dados) {
    const std::filesystem::path p(std::u8string(caminho.begin(), caminho.end()));
    std::error_code erro;
    const auto tamanho = std::filesystem::file_size(p, erro);
    if (erro) return Falha::nao_abre;
    if (tamanho > maior_arquivo) return Falha::grande_demais;
    std::ifstream f(p, std::ios::binary);
    dados.resize(static_cast<std::size_t>(tamanho));
    f.read(reinterpret_cast<char*>(dados.data()), static_cast<std::streamsize>(dados.size()));
    return f ? Falha::nenhuma : Falha::nao_abre;
}

Falha conferir_png(std::span<const std::uint8_t> d, int& largura, int& altura) {
    constexpr std::array<std::uint8_t, 8> assinatura{0x89, 'P', 'N', 'G', '\r', '\n', 0x1A, '\n'};
    if (d.size() < 8 || !std::equal(assinatura.begin(), assinatura.end(), d.begin())) return Falha::nao_e_png;
    std::size_t i = 8;
    bool primeiro = true, dados = false;
    while (d.size() - i >= 12) {
        const std::size_t n = inteiro(d.subspan(i, 4));
        if (n > d.size() - i - 12) return Falha::danificada;
        const auto tipo = inteiro(d.subspan(i + 4, 4));
        if (crc(d.subspan(i + 4, n + 4)) != inteiro(d.subspan(i + 8 + n, 4))) return Falha::danificada;
        if (primeiro) {
            if (tipo != 0x49484452U || n != 13) return Falha::danificada; // IHDR
            const auto w = inteiro(d.subspan(i + 8, 4));
            const auto h = inteiro(d.subspan(i + 12, 4));
            if (w == 0 || h == 0) return Falha::danificada;
            if (w > maior_lado || h > maior_lado || static_cast<std::int64_t>(w) * h > maximo_de_pontos) return Falha::grande_demais;
            largura = static_cast<int>(w);
            altura = static_cast<int>(h);
            primeiro = false;
        }
        if (tipo == 0x49444154U) dados = true; // IDAT
        if (tipo == 0x49454E44U) return dados ? Falha::nenhuma : Falha::danificada; // IEND
        i += n + 12;
    }
    return Falha::danificada;
}

Falha examinar(const std::string& caminho, Exame& saida) {
    return com_memoria([&] {
        Pontos p;
        const auto f = abrir(caminho, p);
        if (f == Falha::nenhuma) saida = medir(p);
        return f;
    });
}

Falha preparar(Figura& saida) {
    return com_memoria([&] {
        const auto& imagem = saida.origem;
        const int reducao = saida.reducao;
        Pontos p;
        if (const auto f = abrir(imagem.arquivo, p); f != Falha::nenhuma) return f;
        // O editor guarda o tamanho; se o arquivo mudou por fora, vale o que o editor sabe.
        const float ex = static_cast<float>(imagem.largura) / static_cast<float>(p.largura);
        const float ey = static_cast<float>(imagem.altura) / static_cast<float>(p.altura);
        if (imagem.tirar_cor) tirar_cor(p, imagem);
        const auto e = medir(p);
        // O corte começa em um múltiplo da redução, para as quatro cópias baterem.
        const int x0 = e.x / reducao * reducao, y0 = e.y / reducao * reducao;
        Pontos corte;
        corte.largura = std::max(1, e.x + e.w - x0);
        corte.altura = std::max(1, e.y + e.h - y0);
        corte.p.resize(static_cast<std::size_t>(corte.largura) * static_cast<std::size_t>(corte.altura));
        if (!e.vazia)
            for (int y = 0; y < corte.altura; ++y)
                std::transform(p.linha(y0 + y) + x0, p.linha(y0 + y) + x0 + corte.largura, corte.linha(y), multiplicar);
        p = {};
        for (int r = reducao; r > 1; r /= 2) corte = metade(corte);

        auto& s = saida.pontos;
        s.largura = saida.largura = corte.largura + 2;
        s.altura = saida.altura = corte.altura + 2;
        s.p.assign(static_cast<std::size_t>(s.largura) * static_cast<std::size_t>(s.altura), 0);
        saida.trechos.assign(static_cast<std::size_t>(s.altura), {0, 0});
        for (int y = 0; y < corte.altura; ++y) {
            const auto* de = corte.linha(y);
            std::copy_n(de, corte.largura, s.linha(y + 1) + 1);
            int a = 0, b = corte.largura;
            while (a < b && de[a] == 0) ++a;
            while (b > a && de[b - 1] == 0) --b;
            if (a < b) saida.trechos[static_cast<std::size_t>(y + 1)] = {a + 1, b + 1};
        }
        const auto r = static_cast<float>(reducao);
        saida.ajuste = Matriz::mover(-1, -1).depois(Matriz::escalar(r, r))
                           .depois(Matriz::mover(static_cast<float>(x0), static_cast<float>(y0))).depois(Matriz::escalar(ex, ey));
        return Falha::nenhuma;
    });
}

Falha Figura::ler() {
    Falha f = Falha::sem_memoria;
    try {
        f = preparar(*this);
    } catch (const std::exception&) {
        pontos = {};
    }
    ocupa_ = f == Falha::nenhuma ? static_cast<std::size_t>(largura) * static_cast<std::size_t>(altura) * 4 : 0;
    estado.store(f == Falha::nenhuma ? pronta : falhou, std::memory_order_release);
    return f;
}

void Figura::soltar() noexcept {
    int e = pronta;
    if (!estado.compare_exchange_strong(e, lendo, std::memory_order_acquire)) return;
    pontos = {};
    trechos = {};
    ocupa_ = 0;
    estado.store(ausente, std::memory_order_release);
}

} // namespace pngtube
