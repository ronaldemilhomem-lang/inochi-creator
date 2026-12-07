/**
P06: protótipo de ossos 2D — hierarquia, cinemática direta (FK), limites por articulação,
CCD e skinning linear (LBS).

Convenções:
- Ângulos em radianos, no sentido de x para y (o mesmo sinal de `atan2(y, x)`).
- Cada osso tem um pai (ou -1), uma origem no quadro do pai (x ao longo do pai), um ângulo de
  repouso relativo ao pai e um comprimento. A pose é um desvio por osso em relação ao repouso
  (a "pose neutra" é desvio zero).
- Limites valem sobre o desvio, levado para (-π, π]. Um intervalo que cruza o zero
  ([-30°, 30°]) funciona como escrito; um intervalo de 2π ou mais não limita.

O FABRIK e o IK analítico de dois ossos, adaptados do Godot (MIT), ficam em `ivt_ik_godot.d`.

SPDX-License-Identifier: BSD-2-Clause
*/
module ivt_ossos;

import std.algorithm : max, min;
import std.exception : enforce;
import std.math : atan2, cos, sin, sqrt, abs, PI, isFinite, floor;

struct Vec {
    double x = 0, y = 0;

    Vec opBinary(string op)(Vec o) const if (op == "+" || op == "-") {
        return mixin("Vec(x " ~ op ~ " o.x, y " ~ op ~ " o.y)");
    }

    Vec opBinary(string op : "*")(double s) const { return Vec(x * s, y * s); }

    double comprimento() const { return sqrt(x * x + y * y); }
    double angulo() const { return atan2(y, x); }
}

double dot(Vec a, Vec b) { return a.x * b.x + a.y * b.y; }

Vec girar(Vec v, double a) {
    immutable c = cos(a), s = sin(a);
    return Vec(c * v.x - s * v.y, s * v.x + c * v.y);
}

Vec unitario(Vec v, Vec reserva = Vec(1, 0)) {
    immutable l = v.comprimento;
    return l > 1e-12 ? v * (1.0 / l) : reserva;
}

/// Leva um ângulo para (-π, π].
double embrulhar(double a) {
    enum double pi = PI, tau = 2 * PI; // em double: comparar com o PI de 80 bits erra a borda
    immutable double t = a - tau * floor((a + pi) / tau);
    return t <= -pi ? t + tau : t;
}

struct Limite {
    bool ativo;
    double minimo = -PI, maximo = PI;
}

/// Prende o desvio ao limite. Fora do intervalo, vai para a borda mais próxima no círculo.
double limitar(double desvio, Limite lim) {
    if (!lim.ativo || lim.maximo - lim.minimo >= 2 * PI)
        return desvio;
    immutable d = embrulhar(desvio);
    if (d >= lim.minimo && d <= lim.maximo)
        return d;
    immutable aMin = abs(embrulhar(d - lim.minimo)), aMax = abs(embrulhar(d - lim.maximo));
    return aMin <= aMax ? lim.minimo : lim.maximo;
}

/// Quanto o desvio passa do limite (0 dentro dele).
double excesso(double desvio, Limite lim) {
    if (!lim.ativo || lim.maximo - lim.minimo >= 2 * PI)
        return 0;
    return abs(embrulhar(desvio - limitar(desvio, lim)));
}

struct Osso {
    int pai = -1;
    Vec origem;            /// no quadro do pai; para a raiz, no mundo
    double anguloRepouso = 0;
    double comprimento = 0;
    Limite limite;
}

struct Quadro {
    Vec posicao;
    double angulo = 0;

    Vec ponta(double comprimento) const { return posicao + girar(Vec(comprimento, 0), angulo); }
    Vec aplicar(Vec local) const { return posicao + girar(local, angulo); }
}

struct Esqueleto {
    Osso[] ossos;

    void validar() const {
        foreach (i, o; ossos) {
            enforce(o.pai < cast(int) i, "o pai precisa vir antes do filho");
            enforce(o.comprimento >= 0 && isFinite(o.comprimento), "comprimento inválido");
        }
    }

    /// Cinemática direta: o quadro de cada osso no mundo.
    Quadro[] fk(const double[] desvios) const {
        enforce(desvios.length == ossos.length, "um desvio por osso");
        auto q = new Quadro[ossos.length];
        foreach (i, o; ossos) {
            if (o.pai < 0)
                q[i] = Quadro(o.origem, o.anguloRepouso + desvios[i]);
            else {
                const p = q[o.pai];
                q[i] = Quadro(p.aplicar(o.origem), p.angulo + o.anguloRepouso + desvios[i]);
            }
        }
        return q;
    }

    double anguloPai(const Quadro[] q, size_t i) const {
        return ossos[i].pai < 0 ? 0 : q[ossos[i].pai].angulo;
    }

    /// Desvio que dá ao osso `i` o ângulo `mundo`, com o pai no quadro `q`.
    double desvioPara(const Quadro[] q, size_t i, double mundo) const {
        return embrulhar(mundo - anguloPai(q, i) - ossos[i].anguloRepouso);
    }

    /// Confere se `cadeia` é uma cadeia ligada: cada osso é filho do anterior e nasce na ponta dele.
    void validarCadeia(const size_t[] cadeia, double tolerancia = 1e-9) const {
        enforce(cadeia.length >= 1, "cadeia vazia");
        foreach (k; 1 .. cadeia.length) {
            const o = ossos[cadeia[k]];
            enforce(o.pai == cast(int) cadeia[k - 1], "cadeia não ligada");
            enforce((o.origem - Vec(ossos[cadeia[k - 1]].comprimento, 0)).comprimento <= tolerancia,
                    "osso da cadeia não nasce na ponta do anterior");
        }
    }
}

struct ResultadoIk {
    double[] desvios;
    int iteracoes;
    double distancia;      /// da ponta ao alvo
    bool alcancavel;       /// alvo dentro do alcance da cadeia (sem contar limites)
}

double alcance(const Esqueleto e, const size_t[] cadeia) {
    double total = 0;
    foreach (i; cadeia)
        total += e.ossos[i].comprimento;
    return total;
}

/// CCD (cyclic coordinate descent): da ponta para a raiz, gira cada osso para a ponta apontar
/// para o alvo, prendendo ao limite a cada passo. Referência para os limites.
ResultadoIk ccd(const Esqueleto e, const double[] partida, const size_t[] cadeia, Vec alvo,
                bool usarLimites, double tolerancia = 0.01, int maxIteracoes = 10) {
    e.validarCadeia(cadeia);
    auto d = partida.dup;
    auto q = e.fk(d);
    Vec ponta() { return q[cadeia[$ - 1]].ponta(e.ossos[cadeia[$ - 1]].comprimento); }
    int it = 0;
    while ((ponta() - alvo).comprimento > tolerancia && it < maxIteracoes) {
        foreach_reverse (i; cadeia) {
            const junta = q[i].posicao;
            immutable giro = embrulhar((alvo - junta).angulo - (ponta() - junta).angulo);
            d[i] = embrulhar(d[i] + giro);
            if (usarLimites)
                d[i] = limitar(d[i], e.ossos[i].limite);
            q = e.fk(d);
        }
        ++it;
    }
    return ResultadoIk(d, it, (ponta() - alvo).comprimento,
                       (alvo - q[cadeia[0]].posicao).comprimento <= alcance(e, cadeia));
}

/// Skinning linear: cada vértice é a média, pelos pesos, de onde cada osso o levaria.
/// `pesos[v]` tem um peso por osso; a soma deve ser 1.
Vec[] lbs(const Vec[] repouso, const double[][] pesos, const Quadro[] quadroRepouso, const Quadro[] quadroPose) {
    enforce(pesos.length == repouso.length, "um vetor de pesos por vértice");
    auto saida = new Vec[repouso.length];
    foreach (v, p; repouso) {
        Vec acc;
        foreach (j, w; pesos[v]) {
            if (w == 0)
                continue;
            const local = girar(p - quadroRepouso[j].posicao, -quadroRepouso[j].angulo);
            acc = acc + quadroPose[j].aplicar(local) * w;
        }
        saida[v] = acc;
    }
    return saida;
}

version (unittest) {
    import std.math : isClose;

    enum grau = PI / 180;

    Esqueleto braco3(double l1 = 100, double l2 = 80, double l3 = 40) {
        Esqueleto e;
        e.ossos = [Osso(-1, Vec(10, 20), 0, l1), Osso(0, Vec(l1, 0), 0, l2), Osso(1, Vec(l2, 0), 0, l3)];
        return e;
    }
}

unittest {
    // embrulhar e limites, inclusive o intervalo que cruza o zero
    assert(isClose(embrulhar(3 * PI), PI));
    assert(isClose(embrulhar(-PI), PI));
    assert(isClose(embrulhar(-0.5), -0.5));
    auto lim = Limite(true, -30 * grau, 30 * grau);
    assert(limitar(0, lim) == 0);
    assert(isClose(limitar(10 * grau, lim), 10 * grau));
    assert(isClose(limitar(-50 * grau, lim), -30 * grau));
    assert(isClose(limitar(170 * grau, lim), 30 * grau));
    assert(isClose(limitar(-170 * grau, lim), -30 * grau));
    assert(isClose(excesso(45 * grau, lim), 15 * grau));
    // intervalo sem o zero
    auto cot = Limite(true, 0, 150 * grau);
    assert(isClose(limitar(-10 * grau, cot), 0, 0, 1e-12));
    assert(isClose(limitar(-100 * grau, cot), 0, 0, 1e-12));  // 100° até 0°, 110° até 150°
    assert(isClose(limitar(-120 * grau, cot), 150 * grau));   // 120° até 0°, 90° até 150°
}

unittest {
    // FK: braço reto, depois cotovelo a 90°
    auto e = braco3();
    auto q = e.fk([0.0, 0, 0]);
    assert(isClose(q[2].ponta(40).x, 230) && isClose(q[2].ponta(40).y, 20));
    q = e.fk([0.0, PI / 2, 0]);
    assert(isClose(q[1].posicao.x, 110) && isClose(q[1].posicao.y, 20));
    assert(isClose(q[2].ponta(40).x, 110, 0, 1e-9) && isClose(q[2].ponta(40).y, 140));
    assert(isClose(e.desvioPara(q, 2, PI / 2 + 0.25), 0.25));
}

unittest {
    // CCD alcança um alvo alcançável e respeita limites
    auto e = braco3();
    auto r = ccd(e, [0.0, 0, 0], [0, 1, 2], Vec(120, 120), false, 1e-6, 200);
    assert(r.alcancavel && r.distancia <= 1e-6);
    e.ossos[1].limite = Limite(true, 0, 60 * grau);
    r = ccd(e, [0.0, 0, 0], [0, 1, 2], Vec(120, 120), true, 1e-6, 200);
    assert(excesso(r.desvios[1], e.ossos[1].limite) == 0);
}

unittest {
    // LBS: peso 1 num osso é rígido; pesos meio a meio dão a média
    auto e = braco3();
    const r0 = e.fk([0.0, 0, 0]), r1 = e.fk([0.0, PI / 2, 0]);
    const p = [Vec(150, 20)];
    auto s = lbs(p, [[0.0, 1, 0]], r0, r1);
    assert(isClose(s[0].x, 110, 0, 1e-9) && isClose(s[0].y, 60));
    s = lbs(p, [[0.5, 0.5, 0]], r0, r1);
    assert(isClose(s[0].x, 130, 0, 1e-9) && isClose(s[0].y, 40));
}
