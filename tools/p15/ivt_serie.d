/**
Q13: série de tempos com memória fixa, para as medições que rodam por horas (P15, P19, Q13).

Antes, cada quadro mandado pelo Spout2 guardava 4 números num vetor que só crescia. Com a placa
de vídeo de verdade (centenas de quadros por segundo) isso dava ~150 MB por hora dentro do
próprio editor e confundia a medição de vazamento da Q13.

`Serie` guarda a contagem, a soma e o máximo exatos e uma amostra uniforme de até `CAP` valores
(amostragem de reservatório, semente fixa). Até `CAP` valores os percentis são exatos; depois,
estimados pela amostra (`amostrado` = true). Nada cresce depois de cheio.

SPDX-License-Identifier: BSD-2-Clause
*/
module ivt_serie;

struct Serie {
    enum size_t CAP = 1 << 15;   // 32768 valores = 256 KiB por série
    ulong n;
    double soma = 0, maximo = 0;
    private double[] buf;
    private ulong estado = 0x9E3779B97F4A7C15UL;

    private ulong proximo() nothrow @nogc @safe {
        // xorshift64*: determinístico, sem depender da hora
        estado ^= estado >> 12;
        estado ^= estado << 25;
        estado ^= estado >> 27;
        return estado * 0x2545F4914F6CDD1DUL;
    }

    void add(double v) nothrow @safe {
        if (n == 0 || v > maximo) maximo = v;
        n++;
        soma += v;
        if (buf.length < CAP) {
            if (buf.capacity == 0 && buf.length == 0) buf.reserve(CAP);
            buf ~= v;
            return;
        }
        ulong j = proximo() % n;
        if (j < CAP) buf[cast(size_t) j] = v;
    }

    /// A amostra guardada (todos os valores enquanto n <= CAP).
    const(double)[] valores() const nothrow @nogc @safe { return buf; }

    bool amostrado() const nothrow @nogc @safe { return n > CAP; }

    double media() const nothrow @nogc @safe { return n ? soma / n : 0; }

    void limpar() nothrow @safe {
        n = 0;
        soma = maximo = 0;
        buf.length = 0;
        () @trusted { buf.assumeSafeAppend(); }();
    }
}

/// Uma fase do envio (P15/Q13): quadros, primeiro e último momento e os intervalos entre quadros.
struct Fase {
    import core.time : MonoTime;
    string nome;
    ulong quadros;
    MonoTime primeiro, ultimo;
    Serie intervalosMs;

    void quadro(MonoTime t) nothrow @safe {
        if (quadros) intervalosMs.add((t - ultimo).total!"usecs" / 1000.0);
        else primeiro = t;
        ultimo = t;
        quadros++;
    }

    double fps() const nothrow @safe {
        double dur = quadros > 1 ? (ultimo - primeiro).total!"usecs" / 1e6 : 0;
        return dur > 0 ? (quadros - 1) / dur : 0.0;
    }
}

unittest {
    Serie s;
    foreach (i; 0 .. 100) s.add(i);
    assert(s.n == 100 && s.maximo == 99 && !s.amostrado && s.valores.length == 100);
    assert(s.media == 49.5);
    // muitos valores: a memória para no CAP, máximo e contagem seguem exatos
    Serie g;
    foreach (i; 0 .. 1_000_000) g.add(i % 1000 == 999 ? 50.0 : 1.0);
    g.add(500);
    assert(g.n == 1_000_001 && g.maximo == 500 && g.amostrado && g.valores.length == Serie.CAP);
    // ~0,1% dos valores são 50: a amostra precisa ter perto disso
    size_t altos;
    foreach (v; g.valores) if (v == 50.0) altos++;
    assert(altos > 10 && altos < 70);
    g.limpar();
    assert(g.n == 0 && g.valores.length == 0);

    import core.time : MonoTime, msecs;
    Fase f;
    auto t = MonoTime.currTime;
    foreach (i; 0 .. 11) f.quadro(t + (i * 10).msecs);
    assert(f.quadros == 11 && f.intervalosMs.n == 10 && f.intervalosMs.maximo == 10);
    assert(f.fps > 99 && f.fps < 101);
}
