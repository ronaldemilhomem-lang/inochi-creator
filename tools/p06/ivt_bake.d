/**
P06: bake de ossos em deformações nativas do Inochi2D e as medidas de comparação.

Réplica da avaliação de parâmetros do SDK fixado no BASE.lock (inochi2d, `.deps/inochi2d`):
- `Parameter.mapValue` leva o valor para [0, 1] e prende nas bordas;
- `Parameter.findOffset`/`interpAxis` acha a chave da esquerda e a fração até a próxima;
- `ParameterBindingImpl.interpolateLinear` (bilinear em 2D: primeiro em y, depois em x) e
  `interpolateCubic` (Catmull-Rom uniforme de `inmath.interpolate.cubic`, vizinhos presos às
  bordas; em 2D, quatro linhas em x e depois em y);
- `DeformationStack.push` soma o deslocamento de cada ligação no mesmo desenhável.
A réplica é conferida contra o SDK de verdade pelo build de automação (`avaliar_parametros`).

SPDX-License-Identifier: BSD-2-Clause
*/
module ivt_bake;

import std.algorithm : clamp, max, min, sort;
import std.exception : enforce;
import std.math : abs, ceil, sqrt;
import ivt_ossos;

/// Ligação de deformação de um parâmetro (1D: `eixoY = [0]`).
struct Ligacao {
    double[] eixoX, eixoY = [0];   /// pontos dos eixos, normalizados em [0, 1]
    Vec[][][] valores;             /// [x][y][vértice]: deslocamento em cada chave
    bool cubico;
}

/// `interpAxis`: chave da esquerda e fração até a seguinte.
void acharOffset(const double[] pos, double val, out size_t indice, out double fracao) {
    enforce(pos.length >= 2, "eixo com menos de 2 pontos");
    foreach (i; 0 .. pos.length - 1)
        if (pos[i + 1] > val || i == pos.length - 2) {
            indice = i;
            fracao = (val - pos[i]) / (pos[i + 1] - pos[i]);
            return;
        }
}

/// `inmath.interpolate.cubic`.
Vec cubica(Vec p0, Vec p1, Vec p2, Vec p3, double t) {
    const a = p0 * -0.5 + p1 * 1.5 - p2 * 1.5 + p3 * 0.5;
    const b = p0 - p1 * 2.5 + p2 * 2 - p3 * 0.5;
    const c = p0 * -0.5 + p2 * 0.5;
    return a * (t * t * t) + b * (t * t) + c * t + p1;
}

/// Soma em `saida` o deslocamento da ligação no valor normalizado (x, y).
void somar(const Ligacao l, double x, double y, Vec[] saida) {
    immutable doisD = l.eixoY.length > 1;
    size_t ix, iy;
    double fx, fy = 0;
    acharOffset(l.eixoX, clamp(x, 0.0, 1.0), ix, fx);
    if (doisD)
        acharOffset(l.eixoY, clamp(y, 0.0, 1.0), iy, fy);
    immutable n = saida.length;
    if (!l.cubico) {
        foreach (v; 0 .. n) {
            Vec p0, p1;
            if (doisD) {
                p0 = l.valores[ix][iy][v] + (l.valores[ix][iy + 1][v] - l.valores[ix][iy][v]) * fy;
                p1 = l.valores[ix + 1][iy][v] + (l.valores[ix + 1][iy + 1][v] - l.valores[ix + 1][iy][v]) * fy;
            } else {
                p0 = l.valores[ix][0][v];
                p1 = l.valores[ix + 1][0][v];
            }
            saida[v] = saida[v] + p0 + (p1 - p0) * fx;
        }
        return;
    }
    immutable ptrdiff_t xlen = cast(ptrdiff_t) l.valores.length - 1, ylen = cast(ptrdiff_t) l.valores[0].length - 1;
    immutable ptrdiff_t xk = cast(ptrdiff_t) ix, yk = cast(ptrdiff_t) iy;
    immutable size_t x0 = max(xk - 1, 0), x1 = xk, x2 = xk + 1, x3 = min(xk + 2, xlen);
    foreach (v; 0 .. n) {
        if (doisD) {
            Vec[4] linha;
            foreach (yy; 0 .. 4) {
                immutable size_t yp = clamp(yk + yy - 1, 0, ylen);
                linha[yy] = cubica(l.valores[x0][yp][v], l.valores[x1][yp][v], l.valores[x2][yp][v], l.valores[x3][yp][v], fx);
            }
            saida[v] = saida[v] + cubica(linha[0], linha[1], linha[2], linha[3], fy);
        } else
            saida[v] = saida[v] + cubica(l.valores[x0][0][v], l.valores[x1][0][v], l.valores[x2][0][v], l.valores[x3][0][v], fx);
    }
}

/// Medidas de uma malha deformada contra o repouso e contra a pose exata.
struct Medida {
    double erroMax = 0, erroP95 = 0;  /// distância até a pose exata, px
    int invertidos;                   /// triângulos com det(J) <= 1e-9 (como a P05)
    double razaoArea = 0;             /// área com sinal / área do repouso
}

Medida medir(const Vec[] repouso, const int[] indices, const Vec[] malha, const Vec[] exata) {
    Medida m;
    auto erros = new double[malha.length];
    foreach (i; 0 .. malha.length)
        erros[i] = (malha[i] - exata[i]).comprimento;
    if (erros.length) {
        auto ord = erros.dup;
        sort(ord);
        m.erroMax = ord[$ - 1];
        m.erroP95 = ord[max(0, min(cast(ptrdiff_t) ord.length - 1, cast(ptrdiff_t) ceil(0.95 * ord.length) - 1))];
    }
    double a0 = 0, a1 = 0;
    for (size_t t = 0; t + 2 < indices.length; t += 3) {
        const a = repouso[indices[t]], b = repouso[indices[t + 1]], c = repouso[indices[t + 2]];
        immutable det0 = (b.x - a.x) * (c.y - a.y) - (c.x - a.x) * (b.y - a.y);
        if (abs(det0) < 1e-12)
            continue;
        const p = malha[indices[t]], q = malha[indices[t + 1]], r = malha[indices[t + 2]];
        immutable det1 = (q.x - p.x) * (r.y - p.y) - (r.x - p.x) * (q.y - p.y);
        a0 += abs(det0) / 2;
        a1 += det1 * (det0 > 0 ? 1 : -1) / 2;
        if (det1 / det0 <= 1e-9)
            ++m.invertidos;
    }
    m.razaoArea = a0 > 0 ? a1 / a0 : 0;
    return m;
}

version (unittest) {
    import std.math : isClose;

    Ligacao reta1D(bool cubico) {
        // deslocamento x = 10 * (chave)^2 nas chaves 0, 0.5, 1 (um vértice)
        Ligacao l;
        l.eixoX = [0, 0.5, 1];
        l.valores = [[[Vec(0, 0)]], [[Vec(2.5, 0)]], [[Vec(10, 0)]]];
        l.cubico = cubico;
        return l;
    }
}

unittest {
    size_t i;
    double f;
    acharOffset([0, 0.5, 1], 0.75, i, f);
    assert(i == 1 && isClose(f, 0.5));
    acharOffset([0, 0.5, 1], 1.0, i, f);
    assert(i == 1 && isClose(f, 1.0));
    acharOffset([0, 0.5, 1], 0.0, i, f);
    assert(i == 0 && f == 0);
}

unittest {
    // linear: meio caminho entre as chaves; cúbica: Catmull-Rom com vizinhos presos
    auto s = [Vec(0, 0)];
    somar(reta1D(false), 0.25, 0, s);
    assert(isClose(s[0].x, 1.25));
    s = [Vec(0, 0)];
    somar(reta1D(true), 0.25, 0, s);
    // p0 = p1 = 0 (preso), p2 = 2.5, p3 = 10, t = 0.5
    immutable a = -0.0 + 0 - 1.5 * 2.5 + 0.5 * 10, b = 0 - 0 + 2 * 2.5 - 0.5 * 10, c = 0.5 * 2.5;
    assert(isClose(s[0].x, a * 0.125 + b * 0.25 + c * 0.5));
    // nas chaves, as duas passam pelo valor da chave; fora de [0, 1], prende
    foreach (cub; [false, true]) {
        s = [Vec(0, 0)];
        somar(reta1D(cub), 0.5, 0, s);
        assert(isClose(s[0].x, 2.5));
        s = [Vec(0, 0)];
        somar(reta1D(cub), 7, 0, s);
        assert(isClose(s[0].x, 10));
    }
}

unittest {
    // 2D bilinear: valor = x + 10 y nas chaves de uma grade 2 x 2 é reproduzido exatamente
    Ligacao l;
    l.eixoX = [0, 1];
    l.eixoY = [0, 1];
    l.valores = [[[Vec(0, 0)], [Vec(10, 0)]], [[Vec(1, 0)], [Vec(11, 0)]]];
    auto s = [Vec(0, 0)];
    somar(l, 0.3, 0.6, s);
    assert(isClose(s[0].x, 0.3 + 6));
}

unittest {
    // medir: rotação rígida não inverte e mantém a área; espelho inverte
    const rep = [Vec(0, 0), Vec(1, 0), Vec(0, 1)];
    const rot = [Vec(0, 0), Vec(0, 1), Vec(-1, 0)];
    auto m = medir(rep, [0, 1, 2], rot, rot);
    assert(m.invertidos == 0 && isClose(m.razaoArea, 1) && m.erroMax == 0);
    const esp = [Vec(0, 0), Vec(-1, 0), Vec(0, 1)];
    m = medir(rep, [0, 1, 2], esp, rep);
    assert(m.invertidos == 1 && isClose(m.razaoArea, -1) && isClose(m.erroMax, 2));
}
