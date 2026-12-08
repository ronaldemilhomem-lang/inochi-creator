/**
P11: rasterizador em software para as cenas de teste do rastreamento facial.

    p11_cena <malha.bin> <textura.rgb> <largura_tex> <altura_tex> <casos.txt> <saida.raw>

malha.bin (gerada por tools/p11/cena.py): "IVTM", nv, nt (uint32), posições, normais (float32 ×3),
UV (float32 ×2) e peso da rotação (float32) por vértice, e índices (uint32 ×3) por triângulo, em
metros, com a origem no pivô do pescoço. Cada vértice gira pelo seu peso (1 na cabeça, 0 nos
ombros), como uma pele com um osso só. Cada linha de casos.txt: "ax ay az distancia dx dy largura altura fov_vertical"; escreve
em saida.raw, um quadro depois do outro, largura × altura × 3 bytes (RGB, de cima para baixo).

Convenção dos ângulos (a mesma da P10): R = Rz(−az)·Rx(−ay)·Ry(ax); com ax > 0 o nariz vai para a
direita da tela, com ay > 0 sobe, com az > 0 o topo vai para a direita. A câmera fica na origem
olhando para −z; a cabeça fica em (dx, dy, −distancia), de frente para a câmera.

Render com 2×2 amostras por pixel (média), correção de perspectiva, textura bilinear, luz
difusa vinda da frente, de cima e da esquerda, e um fundo fixo de quarto (gradiente e manchas).
Determinístico: o mesmo arquivo em qualquer máquina.

SPDX-License-Identifier: BSD-2-Clause
*/
module p11_cena;

import std.algorithm : max, min;
import std.conv : to;
import std.file : read, write;
import std.math : PI, cos, floor, sin, sqrt, tan;
import std.stdio : File, stderr, writeln;
import std.string : split, splitLines, strip;

struct Malha {
    float[] pos, nor, uv, peso;
    uint[] idx;
    size_t nv, nt;
}

Malha lerMalha(string caminho) {
    auto d = cast(ubyte[]) read(caminho);
    if (d.length < 12 || d[0 .. 4] != cast(ubyte[]) "IVTM") throw new Exception("malha inválida");
    Malha m;
    m.nv = *cast(uint*) (d.ptr + 4);
    m.nt = *cast(uint*) (d.ptr + 8);
    size_t o = 12;
    float[] f(size_t n) {
        auto r = (cast(float*) (d.ptr + o))[0 .. n].dup;
        o += n * 4;
        return r;
    }
    if (d.length != 12 + m.nv * 9 * 4 + m.nt * 3 * 4) throw new Exception("malha com tamanho errado");
    m.pos = f(m.nv * 3);
    m.nor = f(m.nv * 3);
    m.uv = f(m.nv * 2);
    m.peso = f(m.nv);
    m.idx = (cast(uint*) (d.ptr + o))[0 .. m.nt * 3].dup;
    foreach (i; m.idx)
        if (i >= m.nv) throw new Exception("índice fora");
    return m;
}

double[9] rotacao(double ax, double ay, double az) {
    immutable a = ax * PI / 180, b = -ay * PI / 180, c = -az * PI / 180;
    double[9] ry = [cos(a), 0, sin(a), 0, 1, 0, -sin(a), 0, cos(a)];
    double[9] rx = [1, 0, 0, 0, cos(b), -sin(b), 0, sin(b), cos(b)];
    double[9] rz = [cos(c), -sin(c), 0, sin(c), cos(c), 0, 0, 0, 1];
    double[9] mul(double[9] p, double[9] q) {
        double[9] r = 0;
        foreach (i; 0 .. 3)
            foreach (j; 0 .. 3)
                foreach (k; 0 .. 3) r[i * 3 + j] += p[i * 3 + k] * q[k * 3 + j];
        return r;
    }
    return mul(rz, mul(rx, ry));
}

/// Fundo fixo: gradiente de parede e chão com duas manchas suaves (prateleira e porta).
float[3] fundo(double u, double v) {
    float[3] c;
    foreach (k; 0 .. 3) {
        immutable float[3] topo = [78, 86, 98], baixo = [132, 122, 110];
        c[k] = cast(float) (topo[k] + (baixo[k] - topo[k]) * v);
    }
    // porta escura à esquerda e prateleira clara à direita, de bordas suaves
    double caixa(double x0, double x1, double y0, double y1) {
        immutable s = 0.01;
        double borda(double t, double a, double b) {
            return min(1.0, max(0.0, (t - a) / s)) * min(1.0, max(0.0, (b - t) / s));
        }
        return borda(u, x0, x1) * borda(v, y0, y1);
    }
    immutable porta = caixa(0.04, 0.22, 0.12, 0.98), prat = caixa(0.74, 0.97, 0.30, 0.36);
    foreach (k; 0 .. 3) c[k] = cast(float) (c[k] * (1 - 0.45 * porta) + prat * (175 - c[k]) * 0.8);
    return c;
}

void main(string[] args) {
    if (args.length != 7) {
        stderr.writeln("uso: p11_cena <malha.bin> <textura.rgb> <largura_tex> <altura_tex> <casos.txt> <saida.raw>");
        return;
    }
    auto m = lerMalha(args[1]);
    auto tex = cast(ubyte[]) read(args[2]);
    immutable tw = args[3].to!int, th = args[4].to!int;
    if (tex.length != cast(size_t) tw * th * 3) throw new Exception("textura com tamanho errado");
    auto saida = File(args[6], "wb");
    immutable double[3] luz = () {
        double[3] l = [-0.35, 0.45, 1.0];
        immutable n = sqrt(l[0] * l[0] + l[1] * l[1] + l[2] * l[2]);
        return [l[0] / n, l[1] / n, l[2] / n];
    }();

    foreach (linha; (cast(string) read(args[5])).splitLines) {
        auto c = linha.strip.split;
        if (c.length != 9) continue;
        immutable ax = c[0].to!double, ay = c[1].to!double, az = c[2].to!double;
        immutable dist = c[3].to!double, dx = c[4].to!double, dy = c[5].to!double;
        immutable W = c[6].to!int, H = c[7].to!int, fov = c[8].to!double;
        immutable S = 2;   // amostras por eixo
        immutable w = W * S, h = H * S;
        immutable f = (h / 2.0) / tan(fov * PI / 360);
        auto R = rotacao(ax, ay, az);

        // vértices na câmera e na tela
        auto cx = new double[m.nv], cy = new double[m.nv], cz = new double[m.nv];
        auto sx = new double[m.nv], sy = new double[m.nv];
        auto nx = new float[m.nv], ny = new float[m.nv], nz = new float[m.nv];
        foreach (i; 0 .. m.nv) {
            immutable px = m.pos[i * 3], py = m.pos[i * 3 + 1], pz = m.pos[i * 3 + 2];
            immutable double g = m.peso[i], s0 = 1 - g;
            cx[i] = g * (R[0] * px + R[1] * py + R[2] * pz) + s0 * px + dx;
            cy[i] = g * (R[3] * px + R[4] * py + R[5] * pz) + s0 * py + dy;
            cz[i] = g * (R[6] * px + R[7] * py + R[8] * pz) + s0 * pz - dist;
            sx[i] = w / 2.0 + f * cx[i] / -cz[i];
            sy[i] = h / 2.0 - f * cy[i] / -cz[i];
            immutable qx = m.nor[i * 3], qy = m.nor[i * 3 + 1], qz = m.nor[i * 3 + 2];
            nx[i] = cast(float) (g * (R[0] * qx + R[1] * qy + R[2] * qz) + s0 * qx);
            ny[i] = cast(float) (g * (R[3] * qx + R[4] * qy + R[5] * qz) + s0 * qy);
            nz[i] = cast(float) (g * (R[6] * qx + R[7] * qy + R[8] * qz) + s0 * qz);
        }

        auto prof = new double[w * h];
        prof[] = double.infinity;
        auto img = new float[w * h * 3];
        foreach (y; 0 .. h)
            foreach (x; 0 .. w) {
                auto b = fundo((x + 0.5) / w, (y + 0.5) / h);
                img[(y * w + x) * 3 .. (y * w + x) * 3 + 3] = b[];
            }

        foreach (t; 0 .. m.nt) {
            immutable i0 = m.idx[t * 3], i1 = m.idx[t * 3 + 1], i2 = m.idx[t * 3 + 2];
            if (cz[i0] >= -0.01 || cz[i1] >= -0.01 || cz[i2] >= -0.01) continue;
            immutable x0 = sx[i0], y0 = sy[i0], x1 = sx[i1], y1 = sy[i1], x2 = sx[i2], y2 = sy[i2];
            immutable area = (x1 - x0) * (y2 - y0) - (x2 - x0) * (y1 - y0);
            if (area == 0) continue;
            immutable xmin = max(0, cast(int) floor(min(x0, x1, x2))), xmax = min(w - 1, cast(int) floor(max(x0, x1, x2)));
            immutable ymin = max(0, cast(int) floor(min(y0, y1, y2))), ymax = min(h - 1, cast(int) floor(max(y0, y1, y2)));
            immutable iz0 = 1 / -cz[i0], iz1 = 1 / -cz[i1], iz2 = 1 / -cz[i2];
            foreach (y; ymin .. ymax + 1)
                foreach (x; xmin .. xmax + 1) {
                    immutable px = x + 0.5, py = y + 0.5;
                    immutable b0 = ((x1 - px) * (y2 - py) - (x2 - px) * (y1 - py)) / area;
                    immutable b1 = ((x2 - px) * (y0 - py) - (x0 - px) * (y2 - py)) / area;
                    immutable b2 = 1 - b0 - b1;
                    if (b0 < 0 || b1 < 0 || b2 < 0) continue;
                    // profundidade e atributos com correção de perspectiva
                    immutable wz = b0 * iz0 + b1 * iz1 + b2 * iz2;
                    immutable z = 1 / wz;
                    immutable k = y * w + x;
                    if (z >= prof[k]) continue;
                    immutable p0 = b0 * iz0 * z, p1 = b1 * iz1 * z, p2 = b2 * iz2 * z;
                    double nnx = p0 * nx[i0] + p1 * nx[i1] + p2 * nx[i2];
                    double nny = p0 * ny[i0] + p1 * ny[i1] + p2 * ny[i2];
                    double nnz = p0 * nz[i0] + p1 * nz[i1] + p2 * nz[i2];
                    immutable nn = sqrt(nnx * nnx + nny * nny + nnz * nnz);
                    if (nn > 0) {
                        nnx /= nn;
                        nny /= nn;
                        nnz /= nn;
                    }
                    prof[k] = z;
                    immutable u = p0 * m.uv[i0 * 2] + p1 * m.uv[i1 * 2] + p2 * m.uv[i2 * 2];
                    immutable v = p0 * m.uv[i0 * 2 + 1] + p1 * m.uv[i1 * 2 + 1] + p2 * m.uv[i2 * 2 + 1];
                    // bilinear
                    immutable tx = u * tw - 0.5, ty = (1 - v) * th - 0.5;   // a textura vem de baixo para cima
                    immutable ix = cast(int) floor(tx), iy = cast(int) floor(ty);
                    immutable fx = tx - ix, fy = ty - iy;
                    float[3] cor = 0;
                    foreach (oy; 0 .. 2)
                        foreach (ox; 0 .. 2) {
                            immutable qx = min(tw - 1, max(0, ix + ox)), qy = min(th - 1, max(0, iy + oy));
                            immutable peso = (ox ? fx : 1 - fx) * (oy ? fy : 1 - fy);
                            foreach (ch; 0 .. 3) cor[ch] += cast(float) (peso * tex[(qy * tw + qx) * 3 + ch]);
                        }
                    immutable dif = max(0.0, nnx * luz[0] + nny * luz[1] + nnz * luz[2]);
                    immutable lum = 0.42 + 0.68 * dif;
                    foreach (ch; 0 .. 3) img[k * 3 + ch] = cast(float) min(255.0, cor[ch] * lum);
                }
        }

        // média 2×2
        auto quadro = new ubyte[W * H * 3];
        foreach (y; 0 .. H)
            foreach (x; 0 .. W)
                foreach (ch; 0 .. 3) {
                    float s = 0;
                    foreach (oy; 0 .. S)
                        foreach (ox; 0 .. S) s += img[((y * S + oy) * w + x * S + ox) * 3 + ch];
                    quadro[(y * W + x) * 3 + ch] = cast(ubyte) min(255, max(0, cast(int) (s / (S * S) + 0.5)));
                }
        saida.rawWrite(quadro);
    }
}
