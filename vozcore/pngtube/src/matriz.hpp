#pragma once

#include <algorithm>
#include <cmath>
#include <numbers>

namespace pngtube {

struct Ponto {
    float x = 0, y = 0;
};

// Transformação do plano. Leva (x, y) a (a*x + c*y + e, b*x + d*y + f), a mesma
// ordem que o Direct2D usa.
struct Matriz {
    float a = 1, b = 0, c = 0, d = 1, e = 0, f = 0;

    static Matriz mover(float x, float y) { return {1, 0, 0, 1, x, y}; }
    static Matriz escalar(float x, float y) { return {x, 0, 0, y, 0, 0}; }
    static Matriz girar(float graus) {
        const float r = graus * std::numbers::pi_v<float> / 180;
        return {std::cos(r), std::sin(r), -std::sin(r), std::cos(r), 0, 0};
    }
    // Em volta de um ponto: escala, depois gira, depois move.
    static Matriz em_volta(Ponto o, float sx, float sy, float graus, float dx, float dy) {
        return mover(-o.x, -o.y).depois(escalar(sx, sy)).depois(girar(graus)).depois(mover(o.x + dx, o.y + dy));
    }

    // Primeiro esta, depois a outra.
    Matriz depois(const Matriz& m) const {
        return {a * m.a + b * m.c, a * m.b + b * m.d, c * m.a + d * m.c, c * m.b + d * m.d,
                e * m.a + f * m.c + m.e, e * m.b + f * m.d + m.f};
    }
    Ponto operator()(float x, float y) const { return {a * x + c * y + e, b * x + d * y + f}; }
    float determinante() const { return a * d - b * c; }
    Matriz inversa() const { // só com determinante diferente de zero
        const float k = 1 / determinante();
        return {d * k, -b * k, -c * k, a * k, (c * f - d * e) * k, (b * e - a * f) * k};
    }
    // O maior aumento em qualquer direção.
    float maior_escala() const { return std::sqrt(std::max(a * a + b * b, c * c + d * d)); }

    bool operator==(const Matriz&) const = default;
};

} // namespace pngtube
