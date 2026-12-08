/**
P09: física de pêndulo — a do Inochi2D (SimplePhysics), bit a bit, e as alternativas do protótipo.

- `Pendulo` e `Mola`: réplica do `Pendulum` e do `SpringPendulum` do Inochi2D fixado no BASE.lock
  (`core/nodes/drivers/simplephysics.d` e `phys/system.d`), em `float` e na mesma ordem das contas,
  com as funções do `std.math` e as do inmath (`normalized` e `distance` em `real`). O RK4 é o do
  `PhysicsSystem.tick`, inclusive a volta ao estado anterior quando sai um número não finito.
- `comoSDK`: o `SimplePhysics.updateDriver`: passo do quadro limitado a 10 s, quebrado em passos de
  0,01 s e um passo com o resto; a âncora é a do quadro.
- `passoFixo`: o mesmo modelo em passos fixos, com a âncora interpolada dentro do quadro e a saída
  interpolada entre os dois últimos passos: não depende do FPS.
- `Xpbd`: corrente de N segmentos com restrição de distância (rígida ou com complacência de mola),
  amortecimento com o mesmo sentido do original (fração do crítico, no ângulo e no comprimento),
  gravidade em qualquer direção e vento com rajada, em passos fixos.
- `MolaCorrigida`: o `SpringPendulum` com o amortecimento que o código pretende (ver `Mola.eval`).

SPDX-License-Identifier: BSD-2-Clause
*/
module ivt_fisica;

import std.algorithm : max, min;
import std.math : PI, abs, atan2, cos, exp, isFinite, sin, sqrt;

/// O `vec2` do inmath nas operações que a física usa.
struct V2 {
    float x = 0, y = 0;

    V2 opBinary(string op)(V2 o) const if (op == "+" || op == "-") {
        return V2(mixin("x " ~ op ~ " o.x"), mixin("y " ~ op ~ " o.y"));
    }

    V2 opBinary(string op : "*")(float r) const { return V2(x * r, y * r); }

    V2 opUnary(string op : "-")() const { return V2(-x, -y); }

    void opOpAssign(string op)(V2 o) if (op == "+" || op == "-") {
        mixin("x " ~ op ~ "= o.x;");
        mixin("y " ~ op ~ "= o.y;");
    }

    /// `lengthSquared` e `length` do inmath: quadrados em float, soma e raiz em `real`.
    real comprimento() const {
        real temp = 0;
        temp += x ^^ 2;
        temp += y ^^ 2;
        return sqrt(temp);
    }

    V2 normalizado() const {
        V2 r = this;
        real len = comprimento;
        if (len != 0) {
            r.x = cast(float)(r.x / len);
            r.y = cast(float)(r.y / len);
        }
        return r;
    }
}

/// `distance(a, b)` do inmath: `(a - b).length` devolvido em float.
float distancia(V2 a, V2 b) { return cast(float)(a - b).comprimento; }

/// Parâmetros de um nó SimplePhysics (com os deslocamentos de parâmetro em 1 e 0, como no
/// `beginUpdate`) e da física do boneco.
struct Config {
    bool mola;                  /// model_type "spring_pendulum"
    float gravidade = 1;        /// gravity
    float comprimento = 100;    /// length (px)
    float frequencia = 1;       /// frequency (Hz)
    float amortAngulo = 0.5;    /// angle_damping
    float amortComprimento = 0.5; /// length_damping
    float gravidadeBoneco = 9.8f; /// puppet.physics.gravity
    float pixelsPorMetro = 1000;  /// puppet.physics.pixelsPerMeter

    // como o SimplePhysics.get*, com offsetGravity = offsetFrequency = 1, offsetLength = 0
    float g() const { return (gravidade * 1.0f) * gravidadeBoneco * pixelsPorMetro; }
    float L() const { return comprimento + 0.0f; }
    float f() const { return frequencia * 1.0f; }
    float za() const { return amortAngulo * 1.0f; }
    float zl() const { return amortComprimento * 1.0f; }
}

/// Um sistema que o laço de quadros conduz.
abstract class Sistema {
    V2 ancora, saida;
    long reversoes; /// passos desfeitos por número não finito (o sistema "congela")
    abstract void tick(float h);
    /// Cópia do estado, para avançar a saída até o fim do quadro sem mexer no passo fixo.
    abstract Sistema copia() const;
}

/// `PhysicsSystem` com o RK4 do Inochi2D sobre um vetor de floats.
abstract class SistemaRK4 : Sistema {
    float[] estado, derivada;
    float t = 0;

    abstract void eval(float t);

    override void tick(float h) {
        float[] cur = estado.dup;
        derivada.length = cur.length;
        foreach (i; 0 .. derivada.length) derivada[i] = 0;

        eval(t);
        float[] k1 = derivada.dup;
        foreach (i; 0 .. cur.length) estado[i] = cur[i] + h * k1[i] / 2f;
        eval(t + h / 2f);
        float[] k2 = derivada.dup;
        foreach (i; 0 .. cur.length) estado[i] = cur[i] + h * k2[i] / 2f;
        eval(t + h / 2f);
        float[] k3 = derivada.dup;
        foreach (i; 0 .. cur.length) estado[i] = cur[i] + h * k3[i];
        eval(t + h);
        float[] k4 = derivada.dup;
        foreach (i; 0 .. cur.length) {
            estado[i] = cur[i] + h * (k1[i] + 2 * k2[i] + 2 * k3[i] + k4[i]) / 6f;
            if (!isFinite(estado[i])) {
                foreach (j; 0 .. cur.length) estado[j] = cur[j];
                ++reversoes;
                break;
            }
        }
        t += h;
    }
}

/// `Pendulum`: só o ângulo; a âncora entra recalculando o ângulo pela posição do bob.
final class Pendulo : SistemaRK4 {
    Config c;
    V2 bob_;

    this(Config c, V2 ancora) {
        this.c = c;
        this.ancora = ancora;
        bob_ = ancora + V2(0, c.L());
        estado = [0, 0]; // angle, dAngle
        saida = bob_;
    }

    override Sistema copia() const {
        auto p = new Pendulo(c, ancora);
        p.bob_ = bob_;
        p.estado = estado.dup;
        p.t = t;
        p.saida = saida;
        p.reversoes = reversoes;
        return p;
    }

    override void eval(float t) {
        immutable float angle = estado[0], dAngle = estado[1];
        derivada[0] = dAngle;
        float lengthRatio = c.g() / c.L();
        float critDamp = 2 * sqrt(lengthRatio);
        float dd = -lengthRatio * sin(angle);
        dd -= dAngle * c.za() * critDamp;
        derivada[1] = dd;
    }

    override void tick(float h) {
        V2 dBob = bob_ - ancora;
        estado[0] = atan2(-dBob.x, dBob.y);
        super.tick(h);
        dBob = V2(-sin(estado[0]), cos(estado[0]));
        bob_ = ancora + dBob * c.L();
        saida = bob_;
    }
}

/// `SpringPendulum`: posição e velocidade do bob, mola na direção da âncora.
///
/// O amortecimento do original gira a velocidade para (tangente, raio), amortece e gira de volta,
/// mas a volta usa a velocidade girada (`dBobRot`) no lugar da aceleração girada (`ddBobRot`) em
/// dois termos, e a ida gira no sentido oposto ao da volta. Com amortecimento zero sobra uma
/// força proporcional à velocidade fora da vertical. `corrigida` troca isso pelo amortecimento
/// pretendido (tangencial e radial, frações do crítico).
class Mola : SistemaRK4 {
    Config c;
    bool corrigida;

    this(Config c, V2 ancora, bool corrigida = false) {
        this.c = c;
        this.corrigida = corrigida;
        this.ancora = ancora;
        V2 b = ancora + V2(0, c.L());
        estado = [b.x, b.y, 0, 0]; // bob, dBob
        saida = b;
    }

    override Sistema copia() const {
        auto m = new Mola(c, ancora, corrigida);
        m.estado = estado.dup;
        m.t = t;
        m.saida = saida;
        m.reversoes = reversoes;
        return m;
    }

    override void eval(float t) {
        V2 bob = V2(estado[0], estado[1]), dBob = V2(estado[2], estado[3]);
        derivada[0] = dBob.x;
        derivada[1] = dBob.y;

        float springKsqrt = c.f() * 2 * PI;
        float springK = springKsqrt ^^ 2;
        float g = c.g();
        float restLength = c.L() - g / springK;

        V2 offPos = bob - ancora;
        V2 offPosNorm = offPos.normalizado;

        float lengthRatio = c.g() / c.L();
        float critDampAngle = 2 * sqrt(lengthRatio);
        float critDampLength = 2 * springKsqrt;

        float dist = abs(distancia(ancora, bob));
        V2 force = V2(0, g);
        force -= offPosNorm * (dist - restLength) * springK;
        V2 ddBob = force;

        if (!corrigida) {
            V2 dBobRot = V2(dBob.x * offPosNorm.y + dBob.y * offPosNorm.x, dBob.y * offPosNorm.y - dBob.x * offPosNorm.x);
            V2 ddBobRot = -V2(dBobRot.x * c.za() * critDampAngle, dBobRot.y * c.zl() * critDampLength);
            V2 ddBobDamping = V2(ddBobRot.x * offPosNorm.y - dBobRot.y * offPosNorm.x,
                                 ddBobRot.y * offPosNorm.y + dBobRot.x * offPosNorm.x);
            ddBob += ddBobDamping;
        } else {
            immutable float vr = dBob.x * offPosNorm.x + dBob.y * offPosNorm.y;
            V2 radial = offPosNorm * vr, tangencial = dBob - radial;
            ddBob -= tangencial * (c.za() * critDampAngle) + radial * (c.zl() * critDampLength);
        }
        derivada[2] = ddBob.x;
        derivada[3] = ddBob.y;
    }

    override void tick(float h) {
        super.tick(h);
        saida = V2(estado[0], estado[1]);
    }
}

/// Corrente XPBD de N segmentos (o protótipo nativo), em double.
final class Xpbd : Sistema {
    Config c;
    int n;
    double[] px, py, vx, vy;
    double segL, compl;
    double gx, gy;          /// gravidade (px/s²)
    double ventoX = 0, ventoY = 0, rajada = 0, freqRajada = 0.7;
    double tempo = 0;
    private double[] ox, oy; // posições antes do passo

    /// `direcao` da gravidade (normalizada pelo chamador); vento em px/s² com rajada relativa.
    this(Config c, V2 ancora, int segmentos = 1, double dirX = 0, double dirY = 1) {
        this.c = c;
        this.ancora = ancora;
        n = segmentos;
        immutable double g = c.g();
        gx = g * dirX;
        gy = g * dirY;
        double Lr = c.L();
        if (c.mola) {
            immutable double k = (2 * PI * c.f()) ^^ 2;
            compl = 1 / k;
            Lr = c.L() - g / k; // como o original: em repouso fica no comprimento L
        } else compl = 0;
        segL = Lr / n;
        px = new double[n + 1];
        py = new double[n + 1];
        vx = new double[n + 1];
        vy = new double[n + 1];
        foreach (i; 0 .. n + 1) {
            px[i] = ancora.x;
            py[i] = ancora.y + (c.mola ? c.L() : Lr) * i / n;
            vx[i] = vy[i] = 0;
        }
        saida = V2(cast(float) px[n], cast(float) py[n]);
    }

    override Sistema copia() const {
        auto x = new Xpbd(c, ancora, n);
        x.px = px.dup;
        x.py = py.dup;
        x.vx = vx.dup;
        x.vy = vy.dup;
        x.segL = segL;
        x.compl = compl;
        x.gx = gx;
        x.gy = gy;
        x.ventoX = ventoX;
        x.ventoY = ventoY;
        x.rajada = rajada;
        x.freqRajada = freqRajada;
        x.tempo = tempo;
        x.saida = saida;
        return x;
    }

    override void tick(float hf) {
        immutable double h = hf;
        tempo += h;
        immutable double vento = 1 + rajada * sin(2 * PI * freqRajada * tempo);
        ox.length = px.length;
        oy.length = py.length;
        ox[] = px[];
        oy[] = py[];
        px[0] = ancora.x;
        py[0] = ancora.y;
        foreach (i; 1 .. n + 1) {
            vx[i] += h * (gx + ventoX * vento);
            vy[i] += h * (gy + ventoY * vento);
            px[i] += h * vx[i];
            py[i] += h * vy[i];
        }
        immutable double at = compl / (h * h);
        foreach (i; 1 .. n + 1) {
            immutable double dx = px[i] - px[i - 1], dy = py[i] - py[i - 1];
            immutable double d = sqrt(dx * dx + dy * dy);
            if (d == 0) continue;
            immutable double wa = i == 1 ? 0 : 1, wb = 1;
            immutable double dl = -(d - segL) / (wa + wb + at);
            px[i - 1] -= wa * dl * dx / d;
            py[i - 1] -= wa * dl * dy / d;
            px[i] += wb * dl * dx / d;
            py[i] += wb * dl * dy / d;
        }
        // velocidades e amortecimento (frações do crítico, como no original)
        immutable double wAng = sqrt(c.g() / (segL > 0 ? segL : 1)), wLen = 2 * PI * c.f();
        immutable double fa = exp(-2 * c.za() * wAng * h), fl = exp(-2 * c.zl() * wLen * h);
        foreach (i; 1 .. n + 1) {
            vx[i] = (px[i] - ox[i]) / h;
            vy[i] = (py[i] - oy[i]) / h;
            immutable double dx = px[i] - px[i - 1], dy = py[i] - py[i - 1];
            immutable double d = sqrt(dx * dx + dy * dy);
            if (d == 0) continue;
            immutable double nx = dx / d, ny = dy / d;
            immutable double vr = vx[i] * nx + vy[i] * ny;
            double tx = vx[i] - vr * nx, ty = vy[i] - vr * ny;
            immutable double vr2 = c.mola ? vr * fl : vr;
            vx[i] = tx * fa + vr2 * nx;
            vy[i] = ty * fa + vr2 * ny;
        }
        saida = V2(cast(float) px[n], cast(float) py[n]);
    }
}

// --------------------------------------------------------------------------------------------
// Condução por quadros

struct Quadro {
    double t;  /// tempo do quadro (s)
    V2 ancora; /// posição da âncora no quadro (px)
}

/// Um quadro do `SimplePhysics.updateDriver`: passo do quadro limitado a 10 s, em passos de 0,01 s
/// e o resto.
void quadroSDK(Sistema s, double dt, V2 ancora) {
    float h = min(dt, 10);
    s.ancora = ancora;
    while (h > 0.01) {
        s.tick(0.01);
        h -= 0.01;
    }
    s.tick(h);
}

/// `SimplePhysics.updateDriver` em cada quadro; devolve a saída de cada quadro.
V2[] comoSDK(Sistema s, const Quadro[] qs) {
    V2[] r;
    r.reserve(qs.length);
    foreach (i, q; qs) {
        quadroSDK(s, i == 0 ? 0 : q.t - qs[i - 1].t, q.ancora);
        r ~= s.saida;
    }
    return r;
}

/// Passos fixos de `passo` segundos, com a âncora em linha reta dentro do quadro. A saída do quadro
/// é uma cópia do estado avançada pelo resto do quadro (menos de um passo) com a âncora do quadro:
/// sem atraso, sem misturar âncoras de instantes diferentes, e o estado de verdade só anda em
/// passos fixos (não depende do FPS).
V2[] passoFixo(Sistema s, const Quadro[] qs, double passo) {
    V2[] r;
    r.reserve(qs.length);
    double acc = 0;
    foreach (i, q; qs) {
        if (i == 0) {
            s.ancora = q.ancora;
            r ~= s.saida;
            continue;
        }
        immutable double dt = q.t - qs[i - 1].t;
        immutable V2 a0 = qs[i - 1].ancora, a1 = q.ancora;
        immutable double dq = min(dt, 10.0);
        acc += dq;
        while (acc >= passo) {
            // fração do quadro já percorrida no fim deste passo
            immutable double u = dq > 0 ? min(1.0, (dq - (acc - passo)) / dq) : 1;
            s.ancora = V2(cast(float)(a0.x + (a1.x - a0.x) * u), cast(float)(a0.y + (a1.y - a0.y) * u));
            s.tick(cast(float) passo);
            acc -= passo;
        }
        if (acc > 1e-12) {
            auto c = s.copia();
            c.ancora = a1;
            c.tick(cast(float) acc);
            s.reversoes += c.reversoes - s.reversoes > 0 ? c.reversoes - s.reversoes : 0;
            r ~= c.saida;
        } else {
            s.ancora = a1;
            r ~= s.saida;
        }
    }
    return r;
}

/// Valor do parâmetro no modo AngleLength (ângulo / π, comprimento relativo), com a âncora só
/// transladada, como faz `SimplePhysics.updateOutputs`.
V2 anguloComprimento(V2 saida, V2 ancora, float L) {
    V2 local = (saida - ancora).normalizado;
    immutable float a = atan2(-local.x, local.y) / PI;
    return V2(a, distancia(saida, ancora) / L);
}

/// Energia mecânica por unidade de massa do bob (cinética + potencial gravitacional + mola).
double energia(const Mola m) {
    immutable double vx = m.estado[2], vy = m.estado[3];
    immutable double k = (m.c.f() * 2 * PI) ^^ 2, g = m.c.g();
    immutable double rest = m.c.L() - g / k;
    immutable double dx = m.estado[0] - m.ancora.x, dy = m.estado[1] - m.ancora.y;
    immutable double d = sqrt(dx * dx + dy * dy);
    return 0.5 * (vx * vx + vy * vy) - g * dy + 0.5 * k * (d - rest) ^^ 2;
}

double energia(const Pendulo p) {
    immutable double w = p.estado[1], L = p.c.L(), g = p.c.g();
    return 0.5 * (w * L) ^^ 2 - g * L * cos(cast(double) p.estado[0]);
}

unittest {
    // pêndulo pequeno: período 2π√(L/g) e equilíbrio parado
    Config c;
    c.amortAngulo = 0;
    auto p = new Pendulo(c, V2(0, 0));
    Quadro[] qs;
    foreach (i; 0 .. 2001) qs ~= Quadro(i / 1000.0, V2(i == 0 ? 0 : 1, 0)); // degrau de 1 px
    auto out_ = comoSDK(p, qs);
    // cruza o zero (x = 1) com período ~ 2π√(100/9800) = 0,6347 s
    double[] cruzamentos;
    foreach (i; 1 .. out_.length)
        if ((out_[i - 1].x - 1) < 0 && (out_[i].x - 1) >= 0) cruzamentos ~= qs[i].t;
    assert(cruzamentos.length >= 2);
    assert(abs((cruzamentos[1] - cruzamentos[0]) - 0.6347) < 0.01);
    // parado continua parado
    auto q = new Pendulo(c, V2(5, 5));
    Quadro[] parados;
    foreach (i; 0 .. 100) parados ~= Quadro(i / 60.0, V2(5, 5));
    foreach (v; comoSDK(q, parados)) assert(v.x == 5 && abs(v.y - 105) < 1e-4);
}

unittest {
    // XPBD de 1 segmento rígido segue o pêndulo do original no começo (pequeno ângulo)
    Config c;
    c.amortAngulo = 0;
    Quadro[] qs;
    foreach (i; 0 .. 1441) qs ~= Quadro(i / 1440.0, V2(i == 0 ? 0 : 2, 0));
    auto a = comoSDK(new Pendulo(c, V2(0, 0)), qs);
    auto b = passoFixo(new Xpbd(c, V2(0, 0)), qs, 1.0 / 480);
    // nos primeiros quadros a saída do passo fixo ainda tem o vetor âncora→bob de um passo antes
    double maior = 0;
    foreach (i; 10 .. 400) maior = max(maior, abs(a[i].x - b[i].x));
    assert(maior < 0.2, "XPBD longe do pêndulo");
}

unittest {
    // passo fixo: o mesmo resultado em 60 e em 120 FPS nos quadros comuns (âncora em reta)
    Config c;
    Quadro[] q60, q120;
    foreach (i; 0 .. 121) q60 ~= Quadro(i / 60.0, V2(cast(float)(i * 0.5), 0));
    foreach (i; 0 .. 241) q120 ~= Quadro(i / 120.0, V2(cast(float)(i * 0.25), 0));
    auto a = passoFixo(new Pendulo(c, V2(0, 0)), q60, 1.0 / 240);
    auto b = passoFixo(new Pendulo(c, V2(0, 0)), q120, 1.0 / 240);
    double maior = 0;
    foreach (i; 0 .. 121) maior = max(maior, abs(a[i].x - b[2 * i].x), abs(a[i].y - b[2 * i].y));
    assert(maior < 1e-3, "passo fixo depende do FPS");
}

unittest {
    // XPBD: gravidade inclinada 30° e vento lateral: a corrente para no ângulo da força resultante
    import std.math : atan, tan;
    Config c;
    c.amortAngulo = 1;
    Quadro[] qs;
    foreach (i; 0 .. 60 * 8 + 1) qs ~= Quadro(i / 60.0, V2(0, 0));
    double anguloFinal(Xpbd x) {
        auto out_ = passoFixo(x, qs, 1.0 / 480);
        return atan2(cast(double) out_[$ - 1].x, cast(double) out_[$ - 1].y) * 180 / PI;
    }
    assert(abs(anguloFinal(new Xpbd(c, V2(0, 0), 1, sin(PI / 6), cos(PI / 6))) - 30) < 0.5);
    auto v = new Xpbd(c, V2(0, 0), 4);
    v.ventoX = c.g() * tan(20 * PI / 180);
    assert(abs(anguloFinal(v) - 20) < 0.5, "vento");
    // rajada: oscila em volta e não diverge
    auto r = new Xpbd(c, V2(0, 0), 4);
    r.ventoX = c.g() * 0.3;
    r.rajada = 0.5;
    foreach (p; passoFixo(r, qs, 1.0 / 480)) assert(isFinite(p.x) && abs(p.x) < c.L() && p.y > 0);
}
