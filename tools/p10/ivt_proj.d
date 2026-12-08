/**
P10: câmera da referência 3D — rotação da cabeça pelos ângulos de VTuber e projeção para pixels.

Convenção (proposta para a E03; ângulos em graus):
- `ax` vira a cabeça: com `ax > 0` o nariz vai para a direita da tela;
- `ay` acena: com `ay > 0` o nariz sobe;
- `az` inclina: com `az > 0` o topo da cabeça vai para a direita da tela.
A rotação é R = Rz(-az) · Rx(-ay) · Ry(ax), aplicada à cabeça (vetores coluna): vira, depois acena,
depois inclina. Eixos do glTF: Y para cima e a cabeça olhando para +Z; a câmera fica em +Z.

Pixels: x para a direita e y para baixo, origem no canto de cima, como no ImGui e no Inochi2D.

SPDX-License-Identifier: BSD-2-Clause
*/
module ivt_proj;

import std.math : PI, cos, sin, tan;

/// Matriz 4x4 em colunas (como o OpenGL espera).
struct Mat4 {
    double[16] m = [1, 0, 0, 0, 0, 1, 0, 0, 0, 0, 1, 0, 0, 0, 0, 1];

    ref double opIndex(size_t lin, size_t col) return { return m[col * 4 + lin]; }
    double opIndex(size_t lin, size_t col) const { return m[col * 4 + lin]; }

    Mat4 opBinary(string op : "*")(const Mat4 b) const {
        Mat4 r;
        foreach (i; 0 .. 4)
            foreach (j; 0 .. 4) {
                double s = 0;
                foreach (k; 0 .. 4) s += this[i, k] * b[k, j];
                r[i, j] = s;
            }
        return r;
    }

    double[4] vezes(double[4] v) const {
        double[4] r = 0;
        foreach (i; 0 .. 4)
            foreach (k; 0 .. 4) r[i] += this[i, k] * v[k];
        return r;
    }

    float[16] emFloat() const {
        float[16] r;
        foreach (i; 0 .. 16) r[i] = cast(float) m[i];
        return r;
    }
}

Mat4 rotY(double a) {
    Mat4 r;
    r[0, 0] = cos(a);
    r[0, 2] = sin(a);
    r[2, 0] = -sin(a);
    r[2, 2] = cos(a);
    return r;
}

Mat4 rotX(double a) {
    Mat4 r;
    r[1, 1] = cos(a);
    r[1, 2] = -sin(a);
    r[2, 1] = sin(a);
    r[2, 2] = cos(a);
    return r;
}

Mat4 rotZ(double a) {
    Mat4 r;
    r[0, 0] = cos(a);
    r[0, 1] = -sin(a);
    r[1, 0] = sin(a);
    r[1, 1] = cos(a);
    return r;
}

Mat4 translacao(double x, double y, double z) {
    Mat4 r;
    r[0, 3] = x;
    r[1, 3] = y;
    r[2, 3] = z;
    return r;
}

/// Rotação da cabeça pelos ângulos de VTuber (graus).
Mat4 cabeca(double ax, double ay, double az) {
    immutable double g = PI / 180;
    return rotZ(-az * g) * rotX(-ay * g) * rotY(ax * g);
}

struct Camera {
    bool perspectiva = true;
    double fov = 30;          /// vertical, graus
    double distancia = 3;     /// câmera em (0, 0, distancia)
    double meiaAltura = 0.8;  /// ortográfica: metade da altura visível
    double perto = 0.1, longe = 10;

    Mat4 vista() const { return translacao(0, 0, -distancia); }

    Mat4 projecao(double aspecto) const {
        Mat4 p;
        if (perspectiva) {
            immutable double f = 1 / tan(fov * PI / 360);
            p = Mat4.init;
            p.m[] = 0;
            p[0, 0] = f / aspecto;
            p[1, 1] = f;
            p[2, 2] = (longe + perto) / (perto - longe);
            p[2, 3] = 2 * longe * perto / (perto - longe);
            p[3, 2] = -1;
        } else {
            immutable double h = meiaAltura, w = meiaAltura * aspecto;
            p[0, 0] = 1 / w;
            p[1, 1] = 1 / h;
            p[2, 2] = -2 / (longe - perto);
            p[2, 3] = -(longe + perto) / (longe - perto);
        }
        return p;
    }
}

/// Pixel do ponto p (espaço da cabeça) visto pela câmera; `profundidade` em [0, 1] como no
/// depth buffer.
double[2] projetar(const Camera c, Mat4 modelo, double[3] p, int largura, int altura, out double profundidade) {
    immutable Mat4 mvp = c.projecao(cast(double) largura / altura) * c.vista() * modelo;
    immutable double[4] q = mvp.vezes([p[0], p[1], p[2], 1]);
    immutable double nx = q[0] / q[3], ny = q[1] / q[3], nz = q[2] / q[3];
    profundidade = nz * 0.5 + 0.5;
    return [(nx * 0.5 + 0.5) * largura, (1 - (ny * 0.5 + 0.5)) * altura];
}

unittest {
    import std.math : abs, isClose;
    Camera c;
    double z;
    // de frente, o centro vai para o meio da imagem
    auto p = projetar(c, cabeca(0, 0, 0), [0, 0, 0], 512, 512, z);
    assert(isClose(p[0], 256) && isClose(p[1], 256) && z > 0 && z < 1);
    // ax > 0: o nariz (+Z) vai para a direita; ay > 0: sobe; az > 0: o topo vai para a direita
    auto n = projetar(c, cabeca(30, 0, 0), [0, 0, 0.5], 512, 512, z);
    assert(n[0] > 256 + 10 && abs(n[1] - 256) < 1e-9);
    n = projetar(c, cabeca(0, 30, 0), [0, 0, 0.5], 512, 512, z);
    assert(n[1] < 256 - 10 && abs(n[0] - 256) < 1e-9);
    n = projetar(c, cabeca(0, 0, 30), [0, 0.5, 0], 512, 512, z);
    assert(n[0] > 256 + 10 && n[1] < 256);
    // ortográfica: 0,8 de meia altura ocupa metade da imagem
    Camera o;
    o.perspectiva = false;
    n = projetar(o, cabeca(0, 0, 0), [0, 0.4, 0], 512, 512, z);
    assert(isClose(n[1], 128) && isClose(n[0], 256));
}
