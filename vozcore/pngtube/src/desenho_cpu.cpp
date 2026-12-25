#include "desenho.hpp"

#include <emmintrin.h>

#include <algorithm>
#include <cmath>

namespace pngtube {
namespace {

struct Area {
    int x0 = 0, y0 = 0, x1 = 0, y1 = 0;
    bool vazia() const { return x0 >= x1 || y0 >= y1; }
};

Area juntar(const Area& a, const Area& b) {
    if (a.vazia()) return b;
    if (b.vazia()) return a;
    return {std::min(a.x0, b.x0), std::min(a.y0, b.y0), std::max(a.x1, b.x1), std::max(a.y1, b.y1)};
}

Area onde_cai(const Matriz& m, float w, float h, int largura, int altura) {
    const Ponto p[4] = {m(0, 0), m(w, 0), m(0, h), m(w, h)};
    float x0 = p[0].x, x1 = x0, y0 = p[0].y, y1 = y0;
    for (const auto& q : p) {
        x0 = std::min(x0, q.x);
        x1 = std::max(x1, q.x);
        y0 = std::min(y0, q.y);
        y1 = std::max(y1, q.y);
    }
    const auto corte = [](float v, int fim) { return static_cast<int>(std::clamp(v, 0.0F, static_cast<float>(fim))); };
    return {corte(std::floor(x0), largura), corte(std::floor(y0), altura), corte(std::ceil(x1), largura), corte(std::ceil(y1), altura)};
}

inline __m128i abrir(std::uint32_t c) { return _mm_unpacklo_epi8(_mm_cvtsi32_si128(static_cast<int>(c)), _mm_setzero_si128()); }
inline std::uint32_t fechar(__m128i v) { return static_cast<std::uint32_t>(_mm_cvtsi128_si32(_mm_packus_epi16(v, v))); }

// Multiplica quatro canais de 0 a 255 por f, de 0 a 256.
inline __m128i vezes(__m128i v, int f) { return _mm_srli_epi16(_mm_mullo_epi16(v, _mm_set1_epi16(static_cast<short>(f))), 8); }

// `de` sobre `para`, os dois com a cor já multiplicada.
inline std::uint32_t sobre(__m128i de, std::uint32_t para) {
    const int a = _mm_extract_epi16(de, 3);
    if (para == 0 || a == 255) return fechar(de);
    return fechar(_mm_add_epi16(de, vezes(abrir(para), 256 - (a + (a >> 7)))));
}

enum class Modo2 { sobre, somar };

// Junta um trecho de linha à tela, quatro pontos por vez.
template <Modo2 modo>
void juntar_linha(const std::uint32_t* de, std::uint32_t* para, std::int64_t n, int forca) {
    const __m128i zero = _mm_setzero_si128(), k = _mm_set1_epi16(static_cast<short>(forca));
    [[maybe_unused]] const __m128i opaco = _mm_set1_epi32(static_cast<int>(0xFF000000U));
    const auto metade = [&](__m128i s, __m128i d) {
        if (forca < 256) s = _mm_srli_epi16(_mm_mullo_epi16(s, k), 8);
        if constexpr (modo == Modo2::somar) {
            return _mm_add_epi16(s, d);
        } else {
            const __m128i tudo = _mm_set1_epi16(256);
            __m128i a = _mm_shufflehi_epi16(_mm_shufflelo_epi16(s, 0xFF), 0xFF);
            a = _mm_add_epi16(a, _mm_srli_epi16(a, 7));
            return _mm_add_epi16(s, _mm_srli_epi16(_mm_mullo_epi16(d, _mm_sub_epi16(tudo, a)), 8));
        }
    };
    for (; n >= 4; n -= 4, de += 4, para += 4) {
        const __m128i s = _mm_loadu_si128(reinterpret_cast<const __m128i*>(de));
        if (_mm_movemask_epi8(_mm_cmpeq_epi32(s, zero)) == 0xFFFF) continue;
        auto* onde = reinterpret_cast<__m128i*>(para);
        if constexpr (modo == Modo2::sobre) {
            // Onde é opaco, só copia.
            if (forca == 256 && _mm_movemask_epi8(_mm_cmpeq_epi32(_mm_and_si128(s, opaco), opaco)) == 0xFFFF) {
                _mm_storeu_si128(onde, s);
                continue;
            }
        }
        const __m128i d = _mm_loadu_si128(onde);
        _mm_storeu_si128(onde, _mm_packus_epi16(metade(_mm_unpacklo_epi8(s, zero), _mm_unpacklo_epi8(d, zero)),
                                                metade(_mm_unpackhi_epi8(s, zero), _mm_unpackhi_epi8(d, zero))));
    }
    for (; n > 0; --n, ++de, ++para)
        if (*de != 0) *para = fechar(metade(abrir(*de), abrir(*para)));
}

// Passa por cada ponto da tela e busca a cor na imagem, misturando os quatro vizinhos.
template <Modo2 modo>
void pintar(const Figura& f, const Matriz& m, int forca, Pontos& tela, const Area& area, std::vector<std::uint32_t>& linha) {
    if (forca <= 0 || std::abs(m.determinante()) < 1e-9F) return;
    const Matriz i = m.inversa();
    // Posições em 16.16, com o meio do ponto da tela no meio do ponto da imagem.
    const auto fixo = [](float v) { return static_cast<std::int64_t>(std::llround(static_cast<double>(v) * 65536)); };
    const std::int64_t du = fixo(i.a), dv = fixo(i.b);
    const std::int64_t fim_u = static_cast<std::int64_t>(f.largura - 1) << 16U, fim_v = static_cast<std::int64_t>(f.altura - 1) << 16U;
    const std::uint32_t* pontos = f.pontos.p.data();
    const __m128i meio = _mm_set1_epi16(128), zero = _mm_setzero_si128();
    for (int y = area.y0; y < area.y1; ++y) {
        const Ponto c = i(static_cast<float>(area.x0) + 0.5F, static_cast<float>(y) + 0.5F);
        std::int64_t u = fixo(c.x - 0.5F), v = fixo(c.y - 0.5F);
        std::int64_t n0 = 0, n1 = area.x1 - area.x0;
        // Só o trecho da linha em que u e v caem dentro da imagem.
        const auto limitar = [&](std::int64_t s, std::int64_t d, std::int64_t de, std::int64_t ate) {
            if (d == 0) {
                if (s < de || s >= ate) n1 = 0;
            } else {
                double a = static_cast<double>(de - s) / static_cast<double>(d), b = static_cast<double>(ate - 1 - s) / static_cast<double>(d);
                if (a > b) std::swap(a, b);
                n0 = std::max(n0, static_cast<std::int64_t>(std::ceil(std::clamp(a, -1e9, 1e9))));
                n1 = std::min(n1, static_cast<std::int64_t>(std::floor(std::clamp(b, -1e9, 1e9))) + 1);
            }
        };
        limitar(v, dv, 0, fim_v);
        if (n0 >= n1) continue;
        // Pula o que é vazio em todas as linhas da imagem por onde esta linha da tela passa.
        // Muito girada, ela passa por linhas demais para valer a pena.
        const auto linha_a = static_cast<std::size_t>((v + n0 * dv) >> 16), linha_b = static_cast<std::size_t>((v + (n1 - 1) * dv) >> 16);
        const auto [primeira, ultima] = std::minmax(linha_a, linha_b);
        std::int64_t de = 0, ate = fim_u;
        if (ultima - primeira < 128) {
            int cheio0 = f.largura, cheio1 = 0;
            for (std::size_t k = primeira; k <= ultima + 1; ++k) {
                const auto& t = f.trechos[k];
                if (t.first >= t.second) continue;
                cheio0 = std::min(cheio0, static_cast<int>(t.first));
                cheio1 = std::max(cheio1, static_cast<int>(t.second));
            }
            if (cheio0 >= cheio1) continue;
            de = std::max<std::int64_t>(0, static_cast<std::int64_t>(cheio0 - 1) << 16U);
            ate = std::min(fim_u, static_cast<std::int64_t>(cheio1) << 16U);
        }
        limitar(u, du, de, ate);
        if (n0 >= n1) continue;
        u += n0 * du;
        v += n0 * dv;
        linha.resize(static_cast<std::size_t>(n1 - n0));
        std::uint32_t* d = linha.data();
        for (std::int64_t n = n0; n < n1; ++n, ++d, u += du, v += dv) {
            const std::uint32_t* p = pontos + (v >> 16) * f.largura + (u >> 16);
            const __m128i cima = _mm_loadl_epi64(reinterpret_cast<const __m128i*>(p));
            const __m128i baixo = _mm_loadl_epi64(reinterpret_cast<const __m128i*>(p + f.largura));
            // O miolo das áreas lisas: os quatro vizinhos são iguais.
            if (p[0] == p[1] && _mm_movemask_epi8(_mm_cmpeq_epi8(cima, baixo)) == 0xFFFF) {
                *d = p[0];
                continue;
            }
            // Primeiro entre as duas linhas, com os dois vizinhos de uma vez; depois entre eles.
            const auto fu = static_cast<short>(u >> 8 & 255), fv = static_cast<short>(v >> 8 & 255);
            const __m128i dois = _mm_srli_epi16(_mm_add_epi16(_mm_add_epi16(
                _mm_mullo_epi16(_mm_unpacklo_epi8(cima, zero), _mm_set1_epi16(static_cast<short>(256 - fv))),
                _mm_mullo_epi16(_mm_unpacklo_epi8(baixo, zero), _mm_set1_epi16(fv))), meio), 8);
            const __m128i pesos = _mm_unpacklo_epi64(_mm_set1_epi16(static_cast<short>(256 - fu)), _mm_set1_epi16(fu));
            const __m128i partes = _mm_mullo_epi16(dois, pesos);
            *d = fechar(_mm_srli_epi16(_mm_add_epi16(_mm_add_epi16(partes, _mm_unpackhi_epi64(partes, partes)), meio), 8));
        }
        juntar_linha<modo>(linha.data(), tela.linha(y) + area.x0 + n0, n1 - n0, forca);
    }
}

class DesenhistaCpu final : public Desenhista {
public:
    bool desenhar(const Quadro& quadro, const Figuras& figuras, const Matriz& tela, int largura, int altura) override {
        if (tela_.largura != largura || tela_.altura != altura) {
            tela_ = {largura, altura, std::vector<std::uint32_t>(static_cast<std::size_t>(largura) * static_cast<std::size_t>(altura))};
            rascunho_ = mascara_ = {};
            suja_ = {};
        }
        limpar(tela_, suja_);
        suja_ = {};
        bytes_ = 0;
        for (const auto& item : quadro.itens) {
            const bool simples = item.b.imagem < 0 && item.mascara_de == item.mascara_ate;
            Figura* a = achar(figuras, item.a.imagem);
            Figura* b = achar(figuras, item.b.imagem);
            const Matriz ma = a != nullptr ? a->ajuste.depois(item.a.lugar).depois(tela) : Matriz{};
            const Matriz mb = b != nullptr ? b->ajuste.depois(item.b.lugar).depois(tela) : Matriz{};
            const Area ra = a != nullptr ? cai(*a, ma) : Area{};
            const Area rb = b != nullptr ? cai(*b, mb) : Area{};
            const Area area = juntar(ra, rb);
            if (area.vazia()) continue;
            suja_ = juntar(suja_, area);
            if (simples) {
                pintar<Modo2::sobre>(*a, ma, forca(item.a.forca * item.opacidade), tela_, area, linha_);
                continue;
            }
            // A mistura é feita à parte: some a imagem velha na medida em que surge a nova.
            preparar_tela(rascunho_);
            if (a != nullptr) pintar<Modo2::somar>(*a, ma, forca(item.a.forca * item.opacidade), rascunho_, ra, linha_);
            if (b != nullptr) pintar<Modo2::somar>(*b, mb, forca(item.b.forca * item.opacidade), rascunho_, rb, linha_);
            const bool com_mascara = item.mascara_ate > item.mascara_de;
            if (com_mascara) {
                preparar_tela(mascara_);
                for (int k = item.mascara_de; k < item.mascara_ate; ++k) {
                    const auto& parte = quadro.mascaras[static_cast<std::size_t>(k)];
                    if (Figura* f = achar(figuras, parte.imagem); f != nullptr)
                        pintar<Modo2::somar>(*f, f->ajuste.depois(parte.lugar).depois(tela), forca(parte.forca), mascara_, area, linha_);
                }
            }
            for (int y = area.y0; y < area.y1; ++y) {
                std::uint32_t* r = rascunho_.linha(y);
                std::uint32_t* d = tela_.linha(y);
                const std::uint32_t* s = com_mascara ? mascara_.linha(y) : nullptr;
                for (int x = area.x0; x < area.x1; ++x) {
                    if (r[x] == 0) continue;
                    __m128i cor = abrir(r[x]);
                    if (s != nullptr) {
                        const int k = static_cast<int>(s[x] >> 24U);
                        if (k == 0) continue;
                        cor = vezes(cor, k + (k >> 7));
                    }
                    d[x] = sobre(cor, d[x]);
                }
            }
            limpar(rascunho_, area);
            if (com_mascara) limpar(mascara_, area);
        }
        if (quadro.cor_forca > 0) tingir(quadro);
        bytes_ += (tela_.p.size() + rascunho_.p.size() + mascara_.p.size()) * 4;
        return true;
    }

    bool copiar(Destino, int largura, int altura, bool, Pontos& saida, bool& pronta) override {
        redimensionar(tela_, largura, altura, saida);
        pronta = true;
        return true;
    }

    bool usa_gpu() const noexcept override { return false; }
    const std::string& nome() const noexcept override { return nome_; }
    std::size_t bytes() const noexcept override { return bytes_; }

private:
    static int forca(float f) { return static_cast<int>(std::lround(std::clamp(f, 0.0F, 1.0F) * 256)); }

    Area cai(const Figura& f, const Matriz& m) const {
        return onde_cai(m, static_cast<float>(f.largura), static_cast<float>(f.altura), tela_.largura, tela_.altura);
    }

    Figura* achar(const Figuras& figuras, int i) {
        if (i < 0 || !figuras[static_cast<std::size_t>(i)]) return nullptr;
        Figura* f = figuras[static_cast<std::size_t>(i)].get();
        if (!f->esta(Figura::pronta)) return nullptr; // ainda está sendo lida
        if (f->pontos.p.empty() && preparar(*f) != Falha::nenhuma) return nullptr; // vieram da placa
        bytes_ += f->bytes();
        return f;
    }

    void preparar_tela(Pontos& p) const {
        if (p.p.empty()) p = {tela_.largura, tela_.altura, std::vector<std::uint32_t>(tela_.p.size())};
    }

    static void limpar(Pontos& p, const Area& a) {
        for (int y = a.y0; y < a.y1; ++y) std::fill(p.linha(y) + a.x0, p.linha(y) + a.x1, 0U);
    }

    void tingir(const Quadro& q) {
        const int k = forca(q.cor_forca);
        const auto canal = [&](int i) { return static_cast<short>(std::lround(q.cor[static_cast<std::size_t>(i)] * 255)); };
        const __m128i cor = _mm_set_epi16(0, 0, 0, 0, 255, canal(0), canal(1), canal(2));
        for (int y = suja_.y0; y < suja_.y1; ++y) {
            std::uint32_t* d = tela_.linha(y);
            for (int x = suja_.x0; x < suja_.x1; ++x) {
                if (d[x] == 0) continue;
                const int a = static_cast<int>(d[x] >> 24U);
                d[x] = (fechar(_mm_add_epi16(vezes(abrir(d[x]), 256 - k), vezes(vezes(cor, a + (a >> 7)), k))) & 0xFFFFFFU) | static_cast<std::uint32_t>(a) << 24U;
            }
        }
    }

    Pontos tela_, rascunho_, mascara_;
    std::vector<std::uint32_t> linha_;
    Area suja_;
    std::size_t bytes_ = 0;
    std::string nome_ = "Processador";
};

} // namespace

void redimensionar(const Pontos& de, int largura, int altura, Pontos& para) {
    para.largura = largura;
    para.altura = altura;
    para.p.resize(static_cast<std::size_t>(largura) * static_cast<std::size_t>(altura));
    if (de.largura == largura && de.altura == altura) {
        para.p = de.p;
        return;
    }
    if (de.p.empty()) {
        std::fill(para.p.begin(), para.p.end(), 0U);
        return;
    }
    // A média de até 4 x 4 pontos espalhados na área que cada ponto novo cobre.
    const float ex = static_cast<float>(de.largura) / static_cast<float>(largura), ey = static_cast<float>(de.altura) / static_cast<float>(altura);
    const int n = std::clamp(static_cast<int>(std::ceil(std::max(ex, ey))), 1, 4);
    std::vector<int> colunas(static_cast<std::size_t>(largura) * static_cast<std::size_t>(n));
    for (std::size_t i = 0; i < colunas.size(); ++i)
        colunas[i] = std::min(de.largura - 1, static_cast<int>((static_cast<float>(i) + 0.5F) * ex / static_cast<float>(n)));
    const auto total = static_cast<std::uint32_t>(n * n);
    for (int y = 0; y < altura; ++y) {
        const std::uint32_t* linhas[4]{};
        for (int k = 0; k < n; ++k)
            linhas[k] = de.linha(std::min(de.altura - 1, static_cast<int>((static_cast<float>(y * n + k) + 0.5F) * ey / static_cast<float>(n))));
        auto* d = para.linha(y);
        for (int x = 0; x < largura; ++x) {
            const int* c = &colunas[static_cast<std::size_t>(x) * static_cast<std::size_t>(n)];
            std::uint32_t baixo = 0, alto = 0; // 16 amostras de 8 bits cabem em 16
            for (int k = 0; k < n; ++k)
                for (int j = 0; j < n; ++j) {
                    const std::uint32_t v = linhas[k][c[j]];
                    baixo += v & 0x00FF00FFU;
                    alto += v >> 8U & 0x00FF00FFU;
                }
            const auto media = [&](std::uint32_t s) { return (s >> 16U) / total << 16U | (s & 0xFFFFU) / total; };
            d[x] = media(baixo) | media(alto) << 8U;
        }
    }
}

std::unique_ptr<Desenhista> criar_desenhista_cpu() { return std::make_unique<DesenhistaCpu>(); }

} // namespace pngtube
