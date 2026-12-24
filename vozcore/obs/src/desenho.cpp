#include "desenho.hpp"

#include <algorithm>
#include <cmath>

namespace {

struct Cor {
    float r, g, b;
};

constexpr Cor roxo{142, 53, 214};
constexpr Cor roxo_escuro{30, 14, 50};
constexpr Cor lilas{207, 141, 255};
constexpr Cor branco{245, 238, 255};
constexpr Cor verde{95, 229, 138};
constexpr Cor amarelo{245, 204, 91};
constexpr Cor vermelho{255, 130, 150};
constexpr Cor cinza{74, 52, 100};

// Distância até a borda de um retângulo arredondado; negativa por dentro.
float retangulo(float x, float y, float cx, float cy, float mx, float my, float raio) {
    const float dx = std::abs(x - cx) - mx + raio;
    const float dy = std::abs(y - cy) - my + raio;
    return std::hypot(std::max(dx, 0.0F), std::max(dy, 0.0F)) + std::min(std::max(dx, dy), 0.0F) - raio;
}

class Tela {
public:
    explicit Tela(std::vector<std::uint8_t>& p) : p_(p) { p_.assign(static_cast<std::size_t>(largura) * altura * 4, 0); }

    // Pinta onde a forma cobre o pixel, com a borda suavizada.
    template <typename Forma>
    void pintar(int x0, int y0, int x1, int y1, Cor c, float alfa, Forma forma) {
        for (int y = std::max(y0, 0); y < std::min(y1, altura); ++y)
            for (int x = std::max(x0, 0); x < std::min(x1, largura); ++x) {
                const float a = alfa * std::clamp(0.5F - forma(static_cast<float>(x) + 0.5F, static_cast<float>(y) + 0.5F), 0.0F, 1.0F);
                if (a <= 0) continue;
                auto* d = &p_[(static_cast<std::size_t>(y) * largura + static_cast<std::size_t>(x)) * 4];
                const auto misturar = [a](std::uint8_t antes, float cor) {
                    return static_cast<std::uint8_t>(std::lround(static_cast<float>(antes) * (1 - a) + cor * a));
                };
                d[0] = misturar(d[0], c.b);
                d[1] = misturar(d[1], c.g);
                d[2] = misturar(d[2], c.r);
                d[3] = misturar(d[3], 255);
            }
    }

private:
    std::vector<std::uint8_t>& p_;
};

} // namespace

void desenhar(std::vector<std::uint8_t>& pixels, const Aparencia& a, bool falando, int acesos) {
    Tela t(pixels);
    if (a.fundo) {
        const float alfa = 1 - static_cast<float>(a.transparencia) / 100;
        const auto caixa = [](float x, float y) { return retangulo(x, y, largura / 2.0F, altura / 2.0F, largura / 2.0F - 2, altura / 2.0F - 2, 18); };
        t.pintar(0, 0, largura, altura, roxo_escuro, alfa, caixa);
        t.pintar(0, 0, largura, altura, lilas, alfa, [&](float x, float y) { return std::abs(caixa(x, y)) - 1; });
    }
    if (a.microfone) {
        constexpr float cx = 62;
        constexpr float cy = altura / 2.0F;
        const auto distancia = [](float x, float y) { return std::hypot(x - cx, y - cy); };
        t.pintar(14, 12, 110, 108, falando ? roxo : cinza, 1, [&](float x, float y) { return distancia(x, y) - 42; });
        t.pintar(14, 12, 110, 108, falando ? branco : lilas, 1, [&](float x, float y) { return std::abs(distancia(x, y) - 43) - 1.5F; });
        t.pintar(40, 25, 85, 95, branco, 1, [](float x, float y) { return retangulo(x, y, cx, cy - 8, 8, 15, 8); });
        t.pintar(40, 45, 85, 90, branco, 1, [](float x, float y) { // o arco do suporte
            const float d = std::abs(std::hypot(x - cx, y - (cy - 3)) - 16) - 1.7F;
            return y < cy - 3 ? std::max(d, cy - 3 - y) : d;
        });
        t.pintar(40, 70, 85, 95, branco, 1, [](float x, float y) {
            return std::min(retangulo(x, y, cx, cy + 17, 1.7F, 4, 1), retangulo(x, y, cx, cy + 22, 9, 1.7F, 1.5F));
        });
    }
    if (a.estado) t.pintar(120, 25, 145, 50, falando ? verde : cinza, 1, [](float x, float y) { return std::hypot(x - 132, y - 37) - 7; });
    if (a.volume) {
        for (int i = 0; i < segmentos; ++i) {
            const float x0 = 124 + static_cast<float>(i) * 15;
            const Cor c = i >= acesos ? cinza : i < 10 ? verde : i < 14 ? amarelo : vermelho;
            t.pintar(static_cast<int>(x0) - 1, 60, static_cast<int>(x0) + 14, 98, c, 1,
                     [x0](float x, float y) { return retangulo(x, y, x0 + 6, 79, 6, 14, 2.5F); });
        }
    }
}
