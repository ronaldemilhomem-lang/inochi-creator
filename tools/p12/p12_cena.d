/**
P12: rasterizador em software para as cenas de corpo e mãos, com pele por ossos (skinning linear).

    p12_cena <corpo.bin> <quadros.bin> <largura> <altura> <fov_vertical> <saida.raw>

corpo.bin (gerado por tools/p12/corpo.py): "IVTC", nv, nt, nb, nw (uint32); posições e normais de
repouso (float32 ×3, metros), cor (float32 ×3, 0–255) por vértice; começo dos pesos de cada
vértice (uint32 × nv+1), osso e peso de cada entrada (uint32 e float32 × nw); índices (uint32 ×3)
por triângulo.

quadros.bin: "IVTQ", nq, nb (uint32); por quadro, nb matrizes 3×4 (float32, linha a linha) que
já levam o vértice de repouso para o espaço da câmera. A câmera fica na origem olhando para −z,
com y para cima. Escreve em saida.raw, um quadro depois do outro, largura × altura × 3 bytes
(RGB, de cima para baixo).

O resto segue o rasterizador da P11: 2×2 amostras por pixel, correção de perspectiva, luz difusa
da frente, de cima e da esquerda, e o mesmo fundo de quarto. Determinístico.

SPDX-License-Identifier: BSD-2-Clause
*/
module p12_cena;

import std.algorithm : max, min;
import std.conv : to;
import std.file : read;
import std.math : PI, floor, sqrt, tan;
import std.stdio : File, stderr;

struct Corpo {
    float[] pos, nor, cor, wval;
    uint[] wofs, widx, idx;
    size_t nv, nt, nb;
}

Corpo lerCorpo(string caminho) {
    auto d = cast(ubyte[]) read(caminho);
    if (d.length < 20 || d[0 .. 4] != cast(ubyte[]) "IVTC") throw new Exception("corpo inválido");
    Corpo c;
    c.nv = *cast(uint*) (d.ptr + 4);
    c.nt = *cast(uint*) (d.ptr + 8);
    c.nb = *cast(uint*) (d.ptr + 12);
    immutable nw = *cast(uint*) (d.ptr + 16);
    size_t o = 20;
    T[] f(T)(size_t n) {
        if (o + n * 4 > d.length) throw new Exception("corpo curto");
        auto r = (cast(T*) (d.ptr + o))[0 .. n].dup;
        o += n * 4;
        return r;
    }
    c.pos = f!float(c.nv * 3);
    c.nor = f!float(c.nv * 3);
    c.cor = f!float(c.nv * 3);
    c.wofs = f!uint(c.nv + 1);
    c.widx = f!uint(nw);
    c.wval = f!float(nw);
    c.idx = f!uint(c.nt * 3);
    if (o != d.length) throw new Exception("corpo com tamanho errado");
    if (c.wofs[c.nv] != nw) throw new Exception("pesos incoerentes");
    foreach (i; c.idx)
        if (i >= c.nv) throw new Exception("índice fora");
    foreach (b; c.widx)
        if (b >= c.nb) throw new Exception("osso fora");
    return c;
}

/// Fundo fixo: o mesmo da P11 (parede, chão, porta e prateleira).
float[3] fundo(double u, double v) {
    float[3] c;
    foreach (k; 0 .. 3) {
        immutable float[3] topo = [78, 86, 98], baixo = [132, 122, 110];
        c[k] = cast(float) (topo[k] + (baixo[k] - topo[k]) * v);
    }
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
        stderr.writeln("uso: p12_cena <corpo.bin> <quadros.bin> <largura> <altura> <fov_vertical> <saida.raw>");
        return;
    }
    auto m = lerCorpo(args[1]);
    auto q = cast(ubyte[]) read(args[2]);
    if (q.length < 12 || q[0 .. 4] != cast(ubyte[]) "IVTQ") throw new Exception("quadros inválidos");
    immutable nq = *cast(uint*) (q.ptr + 4), nbq = *cast(uint*) (q.ptr + 8);
    if (nbq != m.nb || q.length != 12 + cast(size_t) nq * m.nb * 12 * 4) throw new Exception("quadros com tamanho errado");
    auto mats = (cast(float*) (q.ptr + 12))[0 .. cast(size_t) nq * m.nb * 12];
    immutable W = args[3].to!int, H = args[4].to!int, fov = args[5].to!double;
    auto saida = File(args[6], "wb");
    immutable double[3] luz = () {
        double[3] l = [-0.35, 0.45, 1.0];
        immutable n = sqrt(l[0] * l[0] + l[1] * l[1] + l[2] * l[2]);
        return [l[0] / n, l[1] / n, l[2] / n];
    }();
    immutable S = 2;
    immutable w = W * S, h = H * S;
    immutable f = (h / 2.0) / tan(fov * PI / 360);

    // fundo pronto uma vez só
    auto base = new float[w * h * 3];
    foreach (y; 0 .. h)
        foreach (x; 0 .. w) {
            auto b = fundo((x + 0.5) / w, (y + 0.5) / h);
            base[(y * w + x) * 3 .. (y * w + x) * 3 + 3] = b[];
        }
    auto cx = new double[m.nv], cy = new double[m.nv], cz = new double[m.nv];
    auto sx = new double[m.nv], sy = new double[m.nv];
    auto nx = new float[m.nv], ny = new float[m.nv], nz = new float[m.nv];
    auto prof = new double[w * h];
    auto img = new float[w * h * 3];
    auto quadro = new ubyte[W * H * 3];

    foreach (fi; 0 .. nq) {
        auto M = mats[cast(size_t) fi * m.nb * 12 .. cast(size_t) (fi + 1) * m.nb * 12];
        foreach (i; 0 .. m.nv) {
            immutable px = m.pos[i * 3], py = m.pos[i * 3 + 1], pz = m.pos[i * 3 + 2];
            immutable qx = m.nor[i * 3], qy = m.nor[i * 3 + 1], qz = m.nor[i * 3 + 2];
            double ax = 0, ay = 0, az = 0, bx = 0, by = 0, bz = 0;
            foreach (e; m.wofs[i] .. m.wofs[i + 1]) {
                auto a = M[m.widx[e] * 12 .. m.widx[e] * 12 + 12];
                immutable double g = m.wval[e];
                ax += g * (a[0] * px + a[1] * py + a[2] * pz + a[3]);
                ay += g * (a[4] * px + a[5] * py + a[6] * pz + a[7]);
                az += g * (a[8] * px + a[9] * py + a[10] * pz + a[11]);
                bx += g * (a[0] * qx + a[1] * qy + a[2] * qz);
                by += g * (a[4] * qx + a[5] * qy + a[6] * qz);
                bz += g * (a[8] * qx + a[9] * qy + a[10] * qz);
            }
            cx[i] = ax;
            cy[i] = ay;
            cz[i] = az;
            sx[i] = w / 2.0 + f * ax / -az;
            sy[i] = h / 2.0 - f * ay / -az;
            nx[i] = cast(float) bx;
            ny[i] = cast(float) by;
            nz[i] = cast(float) bz;
        }
        prof[] = double.infinity;
        img[] = base[];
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
                    // face de trás (dobra da pele): luz pela normal virada
                    if (nnx * cx[i0] + nny * cy[i0] + nnz * cz[i0] > 0) {
                        nnx = -nnx;
                        nny = -nny;
                        nnz = -nnz;
                    }
                    prof[k] = z;
                    immutable dif = max(0.0, nnx * luz[0] + nny * luz[1] + nnz * luz[2]);
                    immutable lum = 0.38 + 0.72 * dif;
                    foreach (ch; 0 .. 3) {
                        immutable c = p0 * m.cor[i0 * 3 + ch] + p1 * m.cor[i1 * 3 + ch] + p2 * m.cor[i2 * 3 + ch];
                        img[k * 3 + ch] = cast(float) min(255.0, c * lum);
                    }
                }
        }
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
