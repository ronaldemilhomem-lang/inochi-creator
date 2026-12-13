/**
P13: filtros para os sinais do rastreamento (ângulos da cabeça, blendshapes).

Todos recebem uma amostra e o tempo desde a anterior (segundos) e devolvem a amostra filtrada.
Uma amostra NaN (rastreador sem rosto) não muda o estado: o filtro devolve a última saída.

- `Original`: o "Dampen" do Inochi Session 0.8.7 (session/tracking/package.d), que chama
  `inmath.dampen(atual, alvo, dt, 11 - nivel)` sobre o valor já levado para 0..1 pela faixa de
  entrada, e arredonda em 0,0001. O `dampen` escalar do inmath 1.3.2 (a versão do editor) não
  compila com o LDC 1.40: usa `min` sem importar. A cópia abaixo (`dampenInmath`) é a função
  dele linha por linha, com o `min` importado; tools/p13_filtros.py confere que ela dá os mesmos
  bits da original corrigida só nesse import.
- `Mmea`: média móvel exponencial pela constante de tempo (independe da taxa de quadros).
- `UmEuro`: o filtro One Euro (Casiez, Roussel e Vogel, CHI 2012).
- `AmortecidoCritico`: o `inmath.smoothDamp` (oscilador criticamente amortecido).
- `KalmanVelocidade`: Kalman de posição e velocidade constante (ruído de processo na aceleração).

SPDX-License-Identifier: BSD-2-Clause
*/
module ivt_filtros;

import std.math : PI, exp, isNaN, round;

/// Interface comum: filtrar(x, dt).
interface Filtro {
    double filtrar(double x, double dt);
    void zerar();
}

final class Nenhum : Filtro {
    private double ultimo = double.nan;
    double filtrar(double x, double dt) {
        if (!isNaN(x)) ultimo = x;
        return ultimo;
    }

    void zerar() {
        ultimo = double.nan;
    }
}

/// inmath.dampen escalar, versão 1.3.2 (MIT, Copyright 2011-2021 David Herberth, 2021-2024
/// Inochi2D Project), copiado como está, com o `min` que faltava importado.
T dampenInmath(T)(T current, T target, T delta, T maxSpeed = 50) {
    import std.algorithm : max, min;
    import std.math : sqrt;
    T out_ = current;
    T diff = current - target;
    T diffLen = sqrt(diff^^2);
    T direction = diff/diffLen;

    // Actual damping
    if (diffLen > 0) {

        T speed = min(
            max(0.001, 5.0*sqrt((target - current)^^2)) * delta,
            maxSpeed
        );
        T velocity = direction * speed;

        // Set target out
        out_ = ((target + diff) - velocity);

        // Handle overshooting
        diff = target - current;
        if (diff * (out_ - target) > 0.0f) {
            out_ = target;
        }
    }
    return out_;
}

/// O Dampen do Inochi Session: nível 0 = sem filtro; 1 a 10 = inmath.dampen com velocidade máxima
/// 11 − nível, sobre a razão 0..1 da faixa [lo, hi].
final class Original : Filtro {
    alias dampen = dampenInmath!float;

    int nivel;
    double lo, hi;
    private float inVal = 0;
    private bool iniciado;
    private double ultimo = double.nan;

    this(int nivel, double lo, double hi) {
        this.nivel = nivel;
        this.lo = lo;
        this.hi = hi;
    }

    private static float quantize(float v, float passo) {
        return cast(float) (round(v / passo) * passo);
    }

    double filtrar(double x, double dt) {
        if (isNaN(x)) return ultimo;
        // mapValue do Inochi Session: (v − lo) / (hi − lo), limitado a 0..1
        float alvo = cast(float) ((x - lo) / (hi - lo));
        if (alvo < 0) alvo = 0;
        if (alvo > 1) alvo = 1;
        if (!iniciado) {
            inVal = alvo;   // o Session começa em 0; aqui começa no primeiro valor, para não medir a partida
            iniciado = true;
        }
        if (nivel == 0) inVal = alvo;
        else {
            inVal = dampen(inVal, alvo, cast(float) dt, cast(float) (11 - nivel));
            inVal = quantize(inVal, 0.0001f);
        }
        ultimo = lo + inVal * (hi - lo);
        return ultimo;
    }

    void zerar() {
        iniciado = false;
        ultimo = double.nan;
    }
}

/// Média móvel exponencial com constante de tempo tau (segundos).
final class Mmea : Filtro {
    double tau;
    private double y = double.nan;

    this(double tau) {
        this.tau = tau;
    }

    double filtrar(double x, double dt) {
        if (isNaN(x)) return y;
        if (isNaN(y)) y = x;
        else y += (1 - exp(-dt / tau)) * (x - y);
        return y;
    }

    void zerar() {
        y = double.nan;
    }
}

/// One Euro: corte mínimo (Hz), beta (corte cresce com a velocidade, por unidade/s) e corte da
/// derivada (Hz).
final class UmEuro : Filtro {
    double minCorte, beta, corteD;
    private double xa = double.nan, dxa = 0;

    this(double minCorte, double beta, double corteD = 1.0) {
        this.minCorte = minCorte;
        this.beta = beta;
        this.corteD = corteD;
    }

    private static double alfa(double corte, double dt) {
        immutable tau = 1.0 / (2 * PI * corte);
        return 1.0 / (1.0 + tau / dt);
    }

    double filtrar(double x, double dt) {
        if (isNaN(x)) return xa;
        if (isNaN(xa)) {
            xa = x;
            dxa = 0;
            return xa;
        }
        immutable dx = (x - xa) / dt;
        dxa += alfa(corteD, dt) * (dx - dxa);
        immutable corte = minCorte + beta * (dxa < 0 ? -dxa : dxa);
        xa += alfa(corte, dt) * (x - xa);
        return xa;
    }

    void zerar() {
        xa = double.nan;
        dxa = 0;
    }
}

/// inmath.smoothDamp: tempo de suavização (s) e velocidade máxima.
final class AmortecidoCritico : Filtro {
    import inmath.dampen : smoothDamp;

    double tempo, velMax;
    private double y = double.nan, vel = 0;

    this(double tempo, double velMax = 1e6) {
        this.tempo = tempo;
        this.velMax = velMax;
    }

    double filtrar(double x, double dt) {
        if (isNaN(x)) return y;
        if (isNaN(y)) {
            y = x;
            vel = 0;
            return y;
        }
        y = smoothDamp(y, x, vel, tempo, velMax, dt);
        return y;
    }

    void zerar() {
        y = double.nan;
        vel = 0;
    }
}

/// Kalman de dois estados (posição, velocidade); q = densidade do ruído de aceleração,
/// r = variância da medida.
final class KalmanVelocidade : Filtro {
    double q, r;
    private double x = double.nan, v = 0, p00, p01, p11;

    this(double q, double r) {
        this.q = q;
        this.r = r;
    }

    double filtrar(double z, double dt) {
        if (isNaN(z)) return x;
        if (isNaN(x)) {
            x = z;
            v = 0;
            p00 = r;
            p01 = 0;
            p11 = 1e4;
            return x;
        }
        // previsão
        x += v * dt;
        immutable dt2 = dt * dt, dt3 = dt2 * dt;
        immutable n00 = p00 + dt * (2 * p01 + dt * p11) + q * dt3 / 3;
        immutable n01 = p01 + dt * p11 + q * dt2 / 2;
        immutable n11 = p11 + q * dt;
        // correção
        immutable s = n00 + r;
        immutable k0 = n00 / s, k1 = n01 / s;
        immutable y = z - x;
        x += k0 * y;
        v += k1 * y;
        p00 = (1 - k0) * n00;
        p01 = (1 - k0) * n01;
        p11 = n11 - k1 * n01;
        return x;
    }

    void zerar() {
        x = double.nan;
        v = 0;
    }
}

unittest {
    import std.math : abs, isClose, sin;

    // sem filtro e NaN segura a última saída
    auto n = new Nenhum;
    assert(n.filtrar(1, 0.033) == 1 && n.filtrar(double.nan, 0.033) == 1);

    // Original: os níveis 1 a 10 dão a mesma saída em sinais de cabeça a 30 qps (a velocidade
    // máxima 11 − nível nunca chega a limitar: o passo é 5·|diferença|·dt da razão 0..1)
    Original[] o;
    foreach (k; 1 .. 11) o ~= new Original(k, -30, 30);
    foreach (i; 0 .. 300) {
        immutable x = 25 * sin(i * 0.4) + (i % 7) * 0.3;
        immutable r0 = o[0].filtrar(x, 1.0 / 30);
        foreach (f; o[1 .. $]) assert(f.filtrar(x, 1.0 / 30) == r0);
    }
    // e equivale a uma média exponencial de taxa 5/s (alfa = 5·dt), salvo o arredondamento
    auto a = new Original(5, 0, 1);
    a.filtrar(0, 1.0 / 30);
    immutable y1 = a.filtrar(1, 1.0 / 30);
    assert(abs(y1 - 5.0 / 30) < 1e-4);

    // EMA: constante de tempo independe da taxa
    auto e30 = new Mmea(0.1), e60 = new Mmea(0.1);
    e30.filtrar(0, 1.0 / 30);
    e60.filtrar(0, 1.0 / 60);
    double s30, s60;
    foreach (i; 0 .. 3) s30 = e30.filtrar(1, 1.0 / 30);
    foreach (i; 0 .. 6) s60 = e60.filtrar(1, 1.0 / 60);
    assert(isClose(s30, s60, 1e-12));
    assert(isClose(s30, 1 - exp(-1.0), 1e-12));

    // One Euro com beta 0 é uma EMA de corte fixo; com beta alto, segue rápido um degrau
    auto u0 = new UmEuro(1.0, 0), uq = new UmEuro(1.0, 10);
    u0.filtrar(0, 1.0 / 30);
    uq.filtrar(0, 1.0 / 30);
    immutable d0 = u0.filtrar(10, 1.0 / 30), dq = uq.filtrar(10, 1.0 / 30);
    immutable alfa1 = 1.0 / (1.0 + (1.0 / (2 * PI)) * 30);
    assert(isClose(d0, 10 * alfa1, 1e-12));
    assert(dq > d0);

    // Kalman parado converge para a média
    auto kf = new KalmanVelocidade(1, 0.25);
    double z;
    foreach (i; 0 .. 400) z = kf.filtrar(i % 2 ? 1.5 : 0.5, 1.0 / 30);
    assert(abs(z - 1.0) < 0.2);

    // amortecido crítico chega ao alvo sem passar dele
    auto c = new AmortecidoCritico(0.1);
    c.filtrar(0, 1.0 / 30);
    double m = 0;
    foreach (i; 0 .. 60) m = c.filtrar(1, 1.0 / 30);
    assert(m <= 1 + 1e-9 && m > 0.99);
}
