/**
P09: medidas da física (tools/p09/ivt_fisica.d), sem interface.

    p09_fisica legado <entrada.json> <saida.json>
        réplica do SimplePhysics nos casos dados (mesmo formato da ação `fisica_original` do build
        de automação): saída do pêndulo e valor do parâmetro em bits do float
    p09_fisica trilha <motor> <config.json> <quadros.txt> <saida.txt>
        um motor num roteiro de quadros ("t x y" por linha); escreve "x y" do bob por quadro.
        Motores: original (como o SDK), fixo (o modelo original em passos fixos de 1/240 s),
        xpbd (corrente nativa, 1 segmento, passos de 1/480 s), corrigida (mola com o amortecimento
        pretendido, como o SDK); fino e xpbd_fino (passos de 1/14400 s, referência de mesma
        entrada)
    p09_fisica estabilidade
        varredura de frequência, comprimento e amortecimento em 15, 60 e 240 FPS
    p09_fisica energia
        mola sem amortecimento: energia ao longo do tempo no original e na corrigida
    p09_fisica custo
        tempo por quadro de cada motor (1, 32 e 128 nós; corrente de 8 segmentos)

SPDX-License-Identifier: BSD-2-Clause
*/
module p09_fisica;

import ivt_fisica;
import std.algorithm : max, min;
import std.conv : to;
import std.datetime.stopwatch : AutoStart, StopWatch;
import std.file : readText, write;
import std.json;
import std.math : PI, abs, isFinite, sin, sqrt;
import std.stdio : File, writeln;
import std.string : splitLines, strip;
import std.array : split;

double numero(JSONValue v) {
    return v.type == JSONType.integer ? cast(double) v.integer
         : v.type == JSONType.uinteger ? cast(double) v.uinteger : v.floating;
}

uint bits(float v) { return *cast(uint*) &v; }

Config config(JSONValue cfg) {
    double num(string k, double p) { return (k in cfg.object) ? numero(cfg[k]) : p; }
    Config c;
    c.mola = ("mola" in cfg.object) && cfg["mola"].boolean;
    c.gravidade = cast(float) num("gravidade", 1);
    c.comprimento = cast(float) num("comprimento", 100);
    c.frequencia = cast(float) num("frequencia", 1);
    c.amortAngulo = cast(float) num("amort_angulo", 0.5);
    c.amortComprimento = cast(float) num("amort_comprimento", 0.5);
    c.gravidadeBoneco = cast(float) num("gravidade_boneco", 9.8);
    c.pixelsPorMetro = cast(float) num("pixels_por_metro", 1000);
    return c;
}

Sistema criar(string motor, Config c, V2 a0, JSONValue cfg = JSONValue.init) {
    switch (motor) {
        case "original", "fixo", "fino":
            return c.mola ? cast(Sistema) new Mola(c, a0) : new Pendulo(c, a0);
        case "corrigida":
            return c.mola ? cast(Sistema) new Mola(c, a0, true) : new Pendulo(c, a0);
        case "xpbd", "xpbd_fino":
            int seg = 1;
            double dx = 0, dy = 1;
            if (cfg.type == JSONType.object) {
                if ("segmentos" in cfg.object) seg = cast(int) cfg["segmentos"].integer;
                if ("direcao" in cfg.object) {
                    dx = numero(cfg["direcao"][0]);
                    dy = numero(cfg["direcao"][1]);
                }
            }
            auto x = new Xpbd(c, a0, seg, dx, dy);
            if (cfg.type == JSONType.object && "vento" in cfg.object) {
                x.ventoX = numero(cfg["vento"][0]);
                x.ventoY = numero(cfg["vento"][1]);
                if ("rajada" in cfg.object) x.rajada = numero(cfg["rajada"]);
            }
            return x;
        default:
            throw new Exception("motor desconhecido: " ~ motor);
    }
}

/// fino e xpbd_fino: o mesmo modelo em passos de 1/14400 s, com a mesma entrada (âncora nos
/// quadros, em reta entre eles): separam o erro do passo do erro de só ver a âncora nos quadros.
V2[] rodar(string motor, Sistema s, const Quadro[] qs) {
    if (motor == "fixo") return passoFixo(s, qs, 1.0 / 240);
    if (motor == "xpbd") return passoFixo(s, qs, 1.0 / 480);
    if (motor == "fino" || motor == "xpbd_fino") return passoFixo(s, qs, 1.0 / 14400);
    return comoSDK(s, qs);
}

// --------------------------------------------------------------------------------------------

JSONValue legado(JSONValue entrada) {
    JSONValue[] casos;
    foreach (cj; entrada["casos"].array) {
        auto c = config(cj["config"]);
        Quadro[] qs;
        foreach (q; cj["quadros"].array) qs ~= Quadro(numero(q[0]), V2(cast(float) numero(q[1]), cast(float) numero(q[2])));
        Sistema s = c.mola ? cast(Sistema) new Mola(c, qs[0].ancora) : new Pendulo(c, qs[0].ancora);
        JSONValue[] bs;
        auto saidas = comoSDK(s, qs);
        foreach (i, v; saidas) {
            V2 p = anguloComprimento(v, qs[i].ancora, c.L());
            foreach (f; [v.x, v.y, p.x, p.y]) bs ~= JSONValue(bits(f));
        }
        JSONValue o = JSONValue(string[string].init);
        o["bits"] = JSONValue(bs);
        o["reversoes"] = s.reversoes;
        casos ~= o;
    }
    JSONValue r = JSONValue(string[string].init);
    r["casos"] = JSONValue(casos);
    return r;
}

Quadro[] lerQuadros(string caminho) {
    Quadro[] qs;
    foreach (linha; readText(caminho).splitLines) {
        auto p = linha.strip.split;
        if (p.length < 3) continue;
        qs ~= Quadro(p[0].to!double, V2(p[1].to!float, p[2].to!float));
    }
    return qs;
}

int trilha(string motor, string cfgArq, string quadrosArq, string saidaArq) {
    auto cfg = parseJSON(readText(cfgArq));
    auto c = config(cfg);
    auto qs = lerQuadros(quadrosArq);
    auto s = criar(motor, c, qs[0].ancora, cfg);
    auto sw = StopWatch(AutoStart.yes);
    auto saidas = rodar(motor, s, qs);
    immutable double us = sw.peek.total!"nsecs" / 1000.0;
    auto f = File(saidaArq, "w");
    f.writefln("# motor=%s quadros=%d reversoes=%d us=%.1f", motor, qs.length, s.reversoes, us);
    foreach (v; saidas) f.writefln("%.9g %.9g", v.x, v.y);
    return 0;
}

// --------------------------------------------------------------------------------------------

/// Degrau de 50 px na âncora em t = 0,1 s, 3 s de simulação; resultado: ok, trava (passo
/// desfeito por não finito: o pêndulo congela), diverge (sai de 20 comprimentos ou não finito) ou
/// nao_assenta (no último segundo ainda oscila mais que no primeiro).
string desfecho(string motor, Config c, double fps, out long reversoes) {
    Quadro[] qs;
    immutable int n = cast(int)(3 * fps) + 1;
    foreach (i; 0 .. n) {
        immutable double t = i / fps;
        qs ~= Quadro(t, V2(t >= 0.1 ? 50 : 0, 0));
    }
    auto s = criar(motor, c, V2(0, 0));
    V2[] out_;
    try out_ = rodar(motor, s, qs);
    catch (Exception) return "diverge";
    reversoes = s.reversoes;
    double primeiro = 0, ultimo = 0;
    foreach (i, v; out_) {
        if (!isFinite(v.x) || !isFinite(v.y)) return "diverge";
        immutable double d = sqrt((v.x - qs[i].ancora.x) ^^ 2 + (v.y - qs[i].ancora.y) ^^ 2);
        if (d > 20 * max(1.0f, c.L())) return "diverge";
        immutable double desvio = abs(v.x - qs[i].ancora.x);
        if (qs[i].t >= 0.1 && qs[i].t < 1.1) primeiro = max(primeiro, desvio);
        if (qs[i].t >= 2.0) ultimo = max(ultimo, desvio);
    }
    if (reversoes > 0) return "trava";
    if (ultimo > primeiro + 1e-3 && ultimo > 1) return "nao_assenta";
    return "ok";
}

JSONValue estabilidade() {
    JSONValue r = JSONValue(string[string].init);
    JSONValue[] linhas;
    immutable string[] motores = ["original", "fixo", "xpbd"];
    // mola: frequência x amortecimento (comprimento 100)
    foreach (mola; [false, true]) {
        immutable float[] freqs = mola ? [0.5f, 1, 2, 5, 10, 20, 35, 50, 100] : [1.0f];
        immutable float[] comps = mola ? [100.0f] : [0.5f, 1, 2, 5, 10, 100, 1000];
        immutable float[] amorts = [0.0f, 0.5f, 1, 2, 5, 10, 20];
        foreach (f; freqs)
            foreach (L; comps)
                foreach (z; amorts)
                    foreach (fps; [15.0, 60.0, 240.0]) {
                        Config c;
                        c.mola = mola;
                        c.frequencia = f;
                        c.comprimento = L;
                        c.amortAngulo = z;
                        c.amortComprimento = z;
                        JSONValue l = JSONValue(string[string].init);
                        l["mola"] = mola;
                        l["frequencia"] = f;
                        l["comprimento"] = L;
                        l["amort"] = z;
                        l["fps"] = fps;
                        foreach (m; motores) {
                            long rev;
                            l[m] = desfecho(m, c, fps, rev);
                        }
                        linhas ~= l;
                    }
    }
    r["casos"] = JSONValue(linhas);
    // contagem por motor e desfecho
    JSONValue cont = JSONValue(string[string].init);
    foreach (m; motores) {
        long[string] n;
        foreach (l; linhas) n[l[m].str]++;
        JSONValue x = JSONValue(string[string].init);
        foreach (k, v; n) x[k] = v;
        cont[m] = x;
    }
    r["contagem"] = cont;
    return r;
}

/// Sem amortecimento, a energia deveria ficar parada (o RK4 perde um pouco). Degrau na âncora em
/// t = 0, 20 s a 60 FPS; energia relativa à de 0,5 s.
JSONValue energia() {
    JSONValue r = JSONValue(string[string].init);
    JSONValue[] linhas;
    foreach (tipo; ["pendulo", "mola_original", "mola_corrigida"])
        foreach (amp; [20.0f, 60.0f]) {
            Config c;
            c.mola = tipo != "pendulo";
            c.frequencia = 2;
            c.amortAngulo = 0;
            c.amortComprimento = 0;
            Sistema s = tipo == "pendulo" ? cast(Sistema) new Pendulo(c, V2(0, 0)) : new Mola(c, V2(0, 0), tipo == "mola_corrigida");
            double eRef = double.nan, eMin = double.max, eMax = -double.max;
            double[string] marcas;
            foreach (i; 0 .. 60 * 20 + 1) {
                immutable double t = i / 60.0;
                quadroSDK(s, i == 0 ? 0 : 1.0 / 60, V2(i == 0 ? 0 : amp, 0));
                immutable double e = tipo == "pendulo" ? ivt_fisica.energia(cast(Pendulo) s) : ivt_fisica.energia(cast(Mola) s);
                if (i == 30) eRef = e;
                if (i >= 30) {
                    eMin = min(eMin, e);
                    eMax = max(eMax, e);
                }
                if (i == 60) marcas["1s"] = e;
                if (i == 600) marcas["10s"] = e;
                if (i == 1200) marcas["20s"] = e;
            }
            // referência: energia acima do repouso (mínimo da energia potencial)
            immutable double base = tipo == "pendulo" ? -c.g() * c.L() : energiaRepouso(c);
            JSONValue l = JSONValue(string[string].init);
            l["tipo"] = tipo;
            l["degrau_px"] = amp;
            l["reversoes"] = s.reversoes;
            double rel(double e) { return (e - base) / (eRef - base); }
            l["relativa_1s"] = rel(marcas["1s"]);
            l["relativa_10s"] = rel(marcas["10s"]);
            l["relativa_20s"] = rel(marcas["20s"]);
            l["relativa_min"] = rel(eMin);
            l["relativa_max"] = rel(eMax);
            linhas ~= l;
        }
    r["casos"] = JSONValue(linhas);
    return r;
}

double energiaRepouso(Config c) {
    // bob parado em L abaixo da âncora: mola esticada g/k além do repouso
    immutable double k = (c.f() * 2 * PI) ^^ 2, g = c.g();
    return -g * c.L() + 0.5 * k * (g / k) ^^ 2;
}

/// Tempo por quadro a 60 FPS (balanço de 0,5 Hz), por nó, para 1, 32 e 128 nós.
JSONValue custo() {
    JSONValue r = JSONValue(string[string].init);
    JSONValue[] linhas;
    Quadro[] qs;
    foreach (i; 0 .. 600) qs ~= Quadro(i / 60.0, V2(cast(float)(50 * sin(2 * PI * 0.5 * i / 60.0)), 0));
    foreach (motor; ["original", "fixo", "xpbd", "xpbd8"])
        foreach (mola; [false, true]) {
            Config c;
            c.mola = mola;
            c.frequencia = 2;
            JSONValue cfg = JSONValue(string[string].init);
            if (motor == "xpbd8") cfg["segmentos"] = 8;
            immutable string m = motor == "xpbd8" ? "xpbd" : motor;
            double melhor = double.max;
            foreach (rep; 0 .. 5) {
                Sistema[] ss;
                foreach (k; 0 .. 32) ss ~= criar(m, c, V2(0, 0), cfg);
                auto sw = StopWatch(AutoStart.yes);
                foreach (s; ss) rodar(m, s, qs);
                melhor = min(melhor, sw.peek.total!"nsecs" / 1000.0 / (32.0 * qs.length));
            }
            JSONValue l = JSONValue(string[string].init);
            l["motor"] = motor;
            l["mola"] = mola;
            l["us_por_no_por_quadro"] = melhor;
            linhas ~= l;
        }
    r["casos"] = JSONValue(linhas);
    return r;
}

int main(string[] args) {
    if (args.length < 2) {
        writeln("uso: p09_fisica legado|trilha|estabilidade|energia|custo");
        return 2;
    }
    switch (args[1]) {
        case "legado":
            write(args[3], legado(parseJSON(readText(args[2]))).toString());
            return 0;
        case "trilha":
            return trilha(args[2], args[3], args[4], args[5]);
        case "estabilidade":
            writeln(estabilidade().toPrettyString());
            return 0;
        case "energia":
            writeln(energia().toPrettyString());
            return 0;
        case "custo":
            writeln(custo().toPrettyString());
            return 0;
        default:
            writeln("modo desconhecido");
            return 2;
    }
}
