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

// Passa por cada ponto da tela e busca a cor na imagem, misturando os quatro vizinhos.
template <Modo2 modo>
void pintar(const Figura& f, const Matriz& m, int forca, Pontos& tela, const Area& area) {
    if (forca <= 0 || std::abs(m.determinante()) < 1e-9F) return;
    const Matriz i = m.inversa();
    // Posições em 16.16, com o meio do ponto da tela no meio do ponto da imagem.
    const auto fixo = [](float v) { return static_cast<std::int64_t>(std::llround(static_cast<double>(v) * 65536)); };
    const std::int64_t du = fixo(i.a), dv = fixo(i.b);
    const std::int64_t fim_u = static_cast<std::int64_t>(f.largura - 1) << 16U, fim_v = static_cast<std::int64_t>(f.altura - 1) << 16U;
    const bool reta = dv == 0;
    const std::uint32_t* pontos = f.pontos.p.data();
    const __m128i meio = _mm_set1_epi16(128);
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
        if (reta) {
            // Sem giro, a linha inteira vem de duas linhas da imagem: pula o que é vazio.
            const auto& t0 = f.trechos[static_cast<std::size_t>(v >> 16)];
            const auto& t1 = f.trechos[static_cast<std::size_t>(v >> 16) + 1];
            const bool v0 = t0.first >= t0.second, v1 = t1.first >= t1.second;
            if (v0 && v1) continue;
            const int a = v0 ? t1.first : v1 ? t0.first : std::min(t0.first, t1.first);
            const int b = v0 ? t1.second : v1 ? t0.second : std::max(t0.second, t1.second);
            limitar(u, du, static_cast<std::int64_t>(a - 1) << 16U, std::min(fim_u, static_cast<std::int64_t>(b) << 16U));
        } else {
            limitar(u, du, 0, fim_u);
        }
        if (n0 >= n1) continue;
        u += n0 * du;
        v += n0 * dv;
        std::uint32_t* d = tela.linha(y) + area.x0 + n0;
        for (std::int64_t n = n0; n < n1; ++n, ++d, u += du, v += dv) {
            const std::uint32_t* p = pontos + (v >> 16) * f.largura + (u >> 16);
            const std::uint32_t p00 = p[0], p10 = p[1], p01 = p[f.largura], p11 = p[f.largura + 1];
            __m128i cor;
            if (p00 == p10 && p00 == p01 && p00 == p11) { // o miolo das áreas lisas
                if (p00 == 0) continue;
                cor = abrir(p00);
            } else {
                const int fu = static_cast<int>(u >> 8 & 255), fv = static_cast<int>(v >> 8 & 255);
                const __m128i pu = _mm_set1_epi16(static_cast<short>(fu)), qu = _mm_set1_epi16(static_cast<short>(256 - fu));
                const __m128i c0 = _mm_srli_epi16(_mm_add_epi16(_mm_add_epi16(_mm_mullo_epi16(abrir(p00), qu), _mm_mullo_epi16(abrir(p10), pu)), meio), 8);
                const __m128i c1 = _mm_srli_epi16(_mm_add_epi16(_mm_add_epi16(_mm_mullo_epi16(abrir(p01), qu), _mm_mullo_epi16(abrir(p11), pu)), meio), 8);
                cor = _mm_srli_epi16(_mm_add_epi16(_mm_add_epi16(_mm_mullo_epi16(c0, _mm_set1_epi16(static_cast<short>(256 - fv))),
                                                                 _mm_mullo_epi16(c1, _mm_set1_epi16(static_cast<short>(fv)))), meio), 8);
            }
            if (forca < 256) cor = vezes(cor, forca);
            if constexpr (modo == Modo2::sobre) *d = sobre(cor, *d);
            else *d = fechar(_mm_add_epi16(cor, abrir(*d)));
        }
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
                pintar<Modo2::sobre>(*a, ma, forca(item.a.forca * item.opacidade), tela_, area);
                continue;
            }
            // A mistura é feita à parte: some a imagem velha na medida em que surge a nova.
            preparar_tela(rascunho_);
            if (a != nullptr) pintar<Modo2::somar>(*a, ma, forca(item.a.forca * item.opacidade), rascunho_, ra);
            if (b != nullptr) pintar<Modo2::somar>(*b, mb, forca(item.b.forca * item.opacidade), rascunho_, rb);
            const bool com_mascara = item.mascara_ate > item.mascara_de;
            if (com_mascara) {
                preparar_tela(mascara_);
                for (int k = item.mascara_de; k < item.mascara_ate; ++k) {
                    const auto& parte = quadro.mascaras[static_cast<std::size_t>(k)];
                    if (Figura* f = achar(figuras, parte.imagem); f != nullptr)
                        pintar<Modo2::somar>(*f, f->ajuste.depois(parte.lugar).depois(tela), forca(parte.forca), mascara_, area);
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
