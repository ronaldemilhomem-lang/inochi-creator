/**
P08: medidas do protótipo de curvas (tools/p08/ivt_curvas.d), sem interface.

    p08_curvas legado <entrada.json> <saida.json>   réplica do original nos casos dados (bits do float)
    p08_curvas analise                              comportamento do original: tensão, Cubic, Nearest, Stepped
    p08_curvas conversao                            original -> curva nova, e curva nova -> original
    p08_curvas modelo                               Bézier no tempo, alças automáticas, custo por amostra
    p08_curvas editor                               casos de interação do editor gráfico
    p08_curvas desenho                              primitivas e tempo de desenho por cenário

Saída em JSON. Os sorteios usam sementes fixas, então os números se repetem em qualquer máquina
(menos os tempos).

SPDX-License-Identifier: BSD-2-Clause
*/
module p08_curvas;

import ivt_curvas;
import ivt_sequenciador : Taxa, Contador, EntradaQuadro, quadroParaTique, tiqueParaQuadro;
import std.algorithm : max, min, sort, sum;
import std.conv : to;
import std.datetime.stopwatch : AutoStart, StopWatch;
import std.file : readText, write;
import std.json;
import std.math : abs, floor, isClose, sqrt;
import std.random : Mt19937, uniform;
import std.stdio : writeln;

double numero(JSONValue v) {
    return v.type == JSONType.integer ? cast(double) v.integer
         : v.type == JSONType.uinteger ? cast(double) v.uinteger : v.floating;
}

uint bits(float v) { return *cast(uint*) &v; }

// --------------------------------------------------------------------------------------------

JSONValue legado(JSONValue entrada) {
    JSONValue[] casos;
    foreach (cj; entrada["casos"].array) {
        ChaveLegada[] fr;
        foreach (k; cj["chaves"].array)
            fr ~= ChaveLegada(cast(int) numero(k[0]), cast(float) numero(k[1]), cast(float) numero(k[2]));
        immutable modo = cj["modo"].str.to!ModoLegado;
        immutable snap = cj["snap"].boolean;
        JSONValue[] bs;
        foreach (a; cj["amostras"].array)
            bs ~= JSONValue(bits(avaliarLegado(fr, modo, cast(float) numero(a), snap)));
        JSONValue c = JSONValue(string[string].init);
        c["bits"] = JSONValue(bs);
        casos ~= c;
    }
    JSONValue r = JSONValue(string[string].init);
    r["casos"] = JSONValue(casos);
    return r;
}

// --------------------------------------------------------------------------------------------

JSONValue analise() {
    JSONValue r = JSONValue(string[string].init);
    // Bezier do original: h(t) = hermite(0, 2τ, 1, 2τ, t), depois clamp em [0, 1]
    JSONValue[] tens;
    foreach (tau; [0.0f, 0.25f, 0.5f, 0.75f, 1.0f, 1.5f, 1.75f, 2.0f, 3.0f, 4.5f, 5.0f, 6.0f, 10.0f]) {
        float hmin = float.max, hmax = -float.max, desvio = 0, anterior = -float.max;
        bool monotona = true;
        long presos;
        enum N = 10_000;
        foreach (j; 0 .. N + 1) {
            immutable float t = j / cast(float) N;
            immutable float h = legadoHermite(0, 2 * tau, 1, 2 * tau, t);
            hmin = min(hmin, h);
            hmax = max(hmax, h);
            immutable float hc = h < 0 ? 0 : h > 1 ? 1 : h;
            presos += hc != h;
            if (hc < anterior - 1e-6f) monotona = false;
            anterior = hc;
            desvio = max(desvio, abs(hc - t));
        }
        JSONValue l = JSONValue(string[string].init);
        l["tensao"] = tau;
        l["h_min"] = hmin;
        l["h_max"] = hmax;
        l["monotona"] = monotona;
        l["satura"] = tensaoSatura(tau);
        l["fracao_presa"] = presos / cast(double)(N + 1);
        l["desvio_max_do_linear"] = desvio;
        tens ~= l;
    }
    r["bezier_tensao"] = JSONValue(tens);
    // limiares por bissecção: monotonia (derivada mínima em t = 1/2 vale 1,5 - τ) e saturação
    double lo = 0, hi = 10;
    foreach (_; 0 .. 60) {
        immutable m = (lo + hi) / 2;
        bool mono = true;
        double ant = -1;
        foreach (j; 0 .. 20_001) {
            immutable double t = j / 20_000.0;
            immutable double h = 2 * m * (2 * t ^^ 3 - 3 * t ^^ 2 + t) + 3 * t ^^ 2 - 2 * t ^^ 3;
            if (h < ant - 1e-12) mono = false;
            ant = h;
        }
        if (mono) lo = m;
        else hi = m;
    }
    r["bezier_limiar_monotonia"] = lo;
    lo = 0;
    hi = 10;
    foreach (_; 0 .. 60) {
        immutable m = (lo + hi) / 2;
        bool sat;
        foreach (j; 0 .. 20_001) {
            immutable double t = j / 20_000.0;
            immutable double h = 2 * m * (2 * t ^^ 3 - 3 * t ^^ 2 + t) + 3 * t ^^ 2 - 2 * t ^^ 3;
            sat |= h < -1e-12 || h > 1 + 1e-12;
        }
        if (sat) hi = m;
        else lo = m;
    }
    r["bezier_limiar_saturacao"] = lo;

    // Cubic: Catmull-Rom uniforme no índice, ignora o espaçamento. Dados numa reta com
    // espaçamento desigual (0, 10, 100, 110): o original sai da reta e a velocidade salta nas chaves.
    {
        const fr = [ChaveLegada(0, 0), ChaveLegada(10, 10), ChaveLegada(100, 100), ChaveLegada(110, 110)];
        double fora = 0;
        foreach (j; 0 .. 110 * 16 + 1) {
            immutable float f = j / 16.0f;
            fora = max(fora, abs(avaliarLegado(fr, ModoLegado.Cubic, f) - f));
        }
        immutable double e = 1e-3;
        double vel(float f) { return (avaliarLegado(fr, ModoLegado.Cubic, f + e) - avaliarLegado(fr, ModoLegado.Cubic, f - e)) / (2 * e); }
        JSONValue cu = JSONValue(string[string].init);
        cu["chaves"] = "0, 10, 100, 110 com valor = quadro (uma reta)";
        cu["maior_desvio_da_reta"] = fora;
        cu["velocidade_antes_10"] = (avaliarLegado(fr, ModoLegado.Cubic, 10) - avaliarLegado(fr, ModoLegado.Cubic, 9.75f)) / 0.25;
        cu["velocidade_depois_10"] = (avaliarLegado(fr, ModoLegado.Cubic, 10.25f) - avaliarLegado(fr, ModoLegado.Cubic, 10)) / 0.25;
        cu["velocidade_meio_10_100"] = vel(55);
        // a curva nova (automática) na mesma reta
        Curva c;
        foreach (k; fr) c.chaves ~= ChaveCurva(k.quadro * 11_760_000L, k.valor, Interp.bezier, ModoAlca.automatico);
        recalcularAuto(c);
        double foraNova = 0;
        foreach (j; 0 .. 110 * 16 + 1) {
            immutable double f = j / 16.0;
            foraNova = max(foraNova, abs(avaliar(c, f * 11_760_000) - f));
        }
        cu["nova_automatica_maior_desvio"] = foraNova;
        r["cubic_espacamento"] = cu;
    }
    // ultrapassagem em dados sorteados: Cubic original x automática x limitada
    {
        auto gen = Mt19937(8081);
        long trechos, cubFora, autoFora, limFora;
        double cubMax = 0, autoMax = 0, limMax = 0;
        foreach (rodada; 0 .. 1000) {
            ChaveLegada[] fr;
            int q = 0;
            foreach (_; 0 .. 12) {
                fr ~= ChaveLegada(q, uniform(-1.0f, 1.0f, gen));
                q += uniform(1, 60, gen);
            }
            Curva ca, cl;
            foreach (k; fr) {
                ca.chaves ~= ChaveCurva(k.quadro * 11_760_000L, k.valor, Interp.bezier, ModoAlca.automatico);
                cl.chaves ~= ChaveCurva(k.quadro * 11_760_000L, k.valor, Interp.bezier, ModoAlca.limitado);
            }
            recalcularAuto(ca);
            recalcularAuto(cl);
            foreach (i; 0 .. fr.length - 1) {
                ++trechos;
                immutable double a = min(fr[i].valor, fr[i + 1].valor), b = max(fr[i].valor, fr[i + 1].valor);
                double ec = 0, ea = 0, el = 0;
                foreach (j; 1 .. 64) {
                    immutable double f = fr[i].quadro + (fr[i + 1].quadro - fr[i].quadro) * j / 64.0;
                    double excesso(double v) { return max(0.0, a - v, v - b); }
                    ec = max(ec, excesso(avaliarLegado(fr, ModoLegado.Cubic, cast(float) f)));
                    ea = max(ea, excesso(avaliar(ca, f * 11_760_000)));
                    el = max(el, excesso(avaliar(cl, f * 11_760_000)));
                }
                cubFora += ec > 1e-6;
                autoFora += ea > 1e-6;
                limFora += el > 1e-6;
                cubMax = max(cubMax, ec);
                autoMax = max(autoMax, ea);
                limMax = max(limMax, el);
            }
        }
        JSONValue u = JSONValue(string[string].init);
        u["trechos"] = trechos;
        u["cubic_original_fora"] = cubFora;
        u["cubic_original_excesso_max"] = cubMax;
        u["automatica_fora"] = autoFora;
        u["automatica_excesso_max"] = autoMax;
        u["limitada_fora"] = limFora;
        u["limitada_excesso_max"] = limMax;
        r["ultrapassagem"] = u;
    }
    // Nearest no meio exato e Stepped com "travar no FPS"
    {
        const fr = [ChaveLegada(0, 0), ChaveLegada(10, 1), ChaveLegada(20, 2)];
        JSONValue n = JSONValue(string[string].init);
        n["nearest_em_5"] = avaliarLegado(fr, ModoLegado.Nearest, 5);
        n["nearest_em_5_001"] = avaliarLegado(fr, ModoLegado.Nearest, 5.001f);
        JSONValue[] continuo, travado;
        foreach (q; 8 .. 13) {
            continuo ~= JSONValue([q, avaliarLegado(fr, ModoLegado.Stepped, q), avaliarLegado(fr, ModoLegado.Stepped, q + 0.001f)]);
            travado ~= JSONValue([q, avaliarLegado(fr, ModoLegado.Stepped, q + 0.5f, true)]);
        }
        n["stepped_continuo_q_valor_em_q_e_q_mais_0_001"] = JSONValue(continuo);
        n["stepped_travado_q_valor"] = JSONValue(travado);
        n["stepped_ultima_chave_em_20"] = avaliarLegado(fr, ModoLegado.Stepped, 20);
        n["antes_da_primeira"] = avaliarLegado(fr, ModoLegado.Linear, -5);
        n["depois_da_ultima"] = avaliarLegado(fr, ModoLegado.Linear, 25);
        r["bordas"] = n;
    }
    return r;
}

// --------------------------------------------------------------------------------------------

ChaveLegada[] sortearLegado(ref Mt19937 gen, ModoLegado modo, float tensaoMin, float tensaoMax) {
    ChaveLegada[] fr;
    int q = uniform(0, 5, gen);
    immutable n = uniform(2, 13, gen);
    foreach (_; 0 .. n) {
        fr ~= ChaveLegada(q, uniform(-1.0f, 1.0f, gen), uniform(tensaoMin, tensaoMax, gen));
        q += uniform(1, 61, gen);
    }
    return fr;
}

JSONValue conversao() {
    JSONValue r = JSONValue(string[string].init);
    JSONValue[] linhas;
    foreach (modo; [ModoLegado.Nearest, ModoLegado.Linear, ModoLegado.Stepped, ModoLegado.Cubic, ModoLegado.Bezier]) {
        foreach (faixa; modo == ModoLegado.Bezier ? [[0.0f, 4.5f], [4.5f, 10.0f], [10.0f, 100.0f]] : [[0.0f, 1.0f]]) {
            auto gen = Mt19937(800 + cast(uint) modo * 10 + cast(uint) faixa[0]);
            long chavesOriginais, chavesNovas;
            long amostras, difContinuo, difTravado;
            double maxContinuo = 0, maxTravado = 0;
            foreach (taxa; [Taxa(24, 1), Taxa(30, 1), Taxa(60, 1)]) {
                immutable double tpq = taxa.tiquesPorQuadro;
                foreach (rodada; 0 .. 100) {
                    auto fr = sortearLegado(gen, modo, faixa[0], faixa[1]);
                    auto c = doLegado(fr, modo, taxa);
                    chavesOriginais += fr.length;
                    chavesNovas += c.chaves.length;
                    foreach (j; (fr[0].quadro - 2) * 8 .. (fr[$ - 1].quadro + 2) * 8 + 1) {
                        immutable float f = j / 8.0f;
                        ++amostras;
                        immutable double e1 = abs(avaliar(c, cast(double) f * tpq) - avaliarLegado(fr, modo, f));
                        immutable double e2 = abs(avaliar(c, floor(f) * tpq) - avaliarLegado(fr, modo, f, true));
                        difContinuo += e1 > 1e-5;
                        difTravado += e2 > 1e-5;
                        maxContinuo = max(maxContinuo, e1);
                        maxTravado = max(maxTravado, e2);
                    }
                }
            }
            JSONValue l = JSONValue(string[string].init);
            l["modo"] = modo.to!string;
            l["tensao"] = [faixa[0], faixa[1]];
            l["trilhas"] = 300;
            l["chaves_originais"] = chavesOriginais;
            l["chaves_novas"] = chavesNovas;
            l["amostras"] = amostras;
            l["diferentes_continuo"] = difContinuo;
            l["erro_max_continuo"] = maxContinuo;
            l["diferentes_travado"] = difTravado;
            l["erro_max_travado"] = maxTravado;
            linhas ~= l;
        }
    }
    r["do_original"] = JSONValue(linhas);

    // a semântica nova (sem aEsquerda) muda o Stepped só no quadro exato das chaves
    {
        auto gen = Mt19937(8090);
        long chaves, quadrosTravados, mudam;
        foreach (rodada; 0 .. 100) {
            auto fr = sortearLegado(gen, ModoLegado.Stepped, 0, 1);
            auto c = doLegado(fr, ModoLegado.Stepped, Taxa(60, 1));
            c.aEsquerda = false;
            chaves += fr.length;
            foreach (q; fr[0].quadro .. fr[$ - 1].quadro + 1) {
                ++quadrosTravados;
                mudam += abs(avaliar(c, q * 11_760_000.0) - avaliarLegado(fr, ModoLegado.Stepped, q + 0.5f, true)) > 1e-6;
            }
        }
        JSONValue s = JSONValue(string[string].init);
        s["trilhas"] = 100;
        s["chaves"] = chaves;
        s["quadros_travados"] = quadrosTravados;
        s["quadros_que_mudam"] = mudam;
        r["stepped_semantica_nova"] = s;
    }

    // curva nova -> original, por tipo de curva
    {
        immutable taxa = Taxa(60, 1);
        immutable string[] tipos = ["linear_em_quadros", "constante_em_quadros", "bezier_em_quadros", "bezier_fora_do_quadro"];
        JSONValue[] po;
        foreach (tipo, nomeTipo; tipos) {
            auto gen = Mt19937(8091 + cast(uint) tipo);
            long exatas, chavesAntes, chavesDepois;
            double erroQuadro = 0, erroEntre = 0;
            double[] errosCurva;
            foreach (rodada; 0 .. 100) {
                Curva c;
                long t = 0;
                foreach (_; 0 .. uniform(2, 12, gen)) {
                    ChaveCurva k;
                    k.tique = t;
                    k.valor = uniform(-1.0, 1.0, gen);
                    k.interp = tipo == 0 ? Interp.linear : tipo == 1 ? Interp.constante : Interp.bezier;
                    k.modo = ModoAlca.livre;
                    k.entrada = Alca(-uniform(0.0, 20.0, gen) * 11_760_000, uniform(-0.3, 0.3, gen));
                    k.saida = Alca(uniform(0.0, 20.0, gen) * 11_760_000, uniform(-0.3, 0.3, gen));
                    c.chaves ~= k;
                    t += tipo == 3 ? uniform(1, 60 * 11_760_000L, gen) : uniform(1, 60, gen) * 11_760_000L;
                }
                c.aEsquerda = tipo == 1;
                auto ex = paraLegado(c, taxa);
                chavesAntes += c.chaves.length;
                chavesDepois += ex.chaves.length;
                exatas += ex.exata;
                immutable double q0 = tiqueParaQuadro(c.chaves[0].tique, taxa), q1 = tiqueParaQuadro(c.chaves[$ - 1].tique, taxa);
                double ec = 0;
                foreach (j; cast(long) floor(q0) * 4 .. cast(long) floor(q1) * 4 + 1) {
                    immutable double f = j / 4.0;
                    immutable double e = abs(avaliar(c, f * 11_760_000) - avaliarLegado(ex.chaves, ex.modo, cast(float) f));
                    if (j % 4 == 0) {
                        if (f >= q0) erroQuadro = max(erroQuadro, e);
                    } else ec = max(ec, e);
                }
                erroEntre = max(erroEntre, ec);
                errosCurva ~= ec;
            }
            sort(errosCurva);
            JSONValue x = JSONValue(string[string].init);
            x["tipo"] = nomeTipo;
            x["curvas"] = 100;
            x["exatas"] = exatas;
            x["chaves_antes"] = chavesAntes;
            x["chaves_depois"] = chavesDepois;
            x["erro_max_nos_quadros"] = erroQuadro;
            x["erro_entre_quadros_mediana"] = errosCurva[$ / 2];
            x["erro_entre_quadros_max"] = erroEntre;
            po ~= x;
        }
        r["para_original"] = JSONValue(po);
    }
    return r;
}

// --------------------------------------------------------------------------------------------

JSONValue modelo() {
    JSONValue r = JSONValue(string[string].init);
    // Bézier resolvido no tempo: alças sorteadas, inclusive nos extremos (dt = 0 e dt = trecho)
    {
        auto gen = Mt19937(8092);
        long n, somaIt;
        int maxIt;
        double maxErroX = 0;
        foreach (_; 0 .. 20_000) {
            immutable long h = uniform(1, 600, gen) * 11_760_000L;
            ChaveCurva a, b;
            a.tique = uniform(0, 1_000_000, gen) * 11_760_000L;
            b.tique = a.tique + h;
            a.valor = uniform(-1.0, 1.0, gen);
            b.valor = uniform(-1.0, 1.0, gen);
            double extremo(double v) { return [0.0, 1.0, v][uniform(0, 3, gen)]; }
            a.saida = Alca(h * extremo(uniform(0.0, 1.0, gen)), uniform(-5.0, 5.0, gen));
            b.entrada = Alca(-h * extremo(uniform(0.0, 1.0, gen)), uniform(-5.0, 5.0, gen));
            auto s = Segmento.de(a, b);
            foreach (j; 0 .. 50) {
                immutable double t = a.tique + h * uniform(0.0, 1.0, gen);
                immutable u = s.resolver(t);
                ++n;
                somaIt += s.iteracoes;
                maxIt = max(maxIt, s.iteracoes);
                maxErroX = max(maxErroX, abs(s.base + s.xRel(u) - t));
            }
        }
        JSONValue b = JSONValue(string[string].init);
        b["resolucoes"] = n;
        b["iteracoes_media"] = somaIt / cast(double) n;
        b["iteracoes_max"] = maxIt;
        b["erro_max_tempo_tiques"] = maxErroX;
        r["bezier_no_tempo"] = b;
    }
    // alças automáticas: inclinação contínua nas chaves internas
    {
        auto gen = Mt19937(8093);
        double maxSalto = 0;
        long chaves;
        foreach (_; 0 .. 1000) {
            Curva c;
            long t = 0;
            foreach (__; 0 .. 10) {
                c.chaves ~= ChaveCurva(t, uniform(-1.0, 1.0, gen), Interp.bezier, [ModoAlca.automatico, ModoAlca.limitado][uniform(0, 2, gen)]);
                t += uniform(1, 200, gen) * 1_000_000L;
            }
            recalcularAuto(c);
            foreach (i; 1 .. c.chaves.length - 1) {
                ++chaves;
                const k = c.chaves[i];
                maxSalto = max(maxSalto, abs(k.entrada.dv / k.entrada.dt - k.saida.dv / k.saida.dt) * 1_000_000);
            }
        }
        r["auto_chaves_internas"] = chaves;
        r["auto_salto_max_inclinacao_por_megatique"] = maxSalto;
    }
    // custo por amostra: original (procura linear) x nova (busca binária + Newton)
    {
        JSONValue[] custo;
        foreach (n; [10, 100, 1000, 10_000, 36_000]) {
            ChaveLegada[] fr;
            foreach (i; 0 .. n) fr ~= ChaveLegada(i * 2, (i % 7) / 7.0f, 0.5f);
            auto cl = doLegado(fr, ModoLegado.Linear, Taxa(60, 1));
            auto cc = doLegado(fr, ModoLegado.Cubic, Taxa(60, 1));
            immutable int amostras = 20_000;
            double soma = 0;
            auto sw = StopWatch(AutoStart.yes);
            foreach (j; 0 .. amostras) soma += avaliarLegado(fr, ModoLegado.Cubic, (j * 7919 % amostras) * (2.0f * n) / amostras);
            immutable double origNs = sw.peek.total!"nsecs" / cast(double) amostras;
            sw.reset();
            foreach (j; 0 .. amostras) soma += avaliar(cc, (j * 7919 % amostras) * (2.0 * n) / amostras * 11_760_000);
            immutable double novaNs = sw.peek.total!"nsecs" / cast(double) amostras;
            sw.reset();
            foreach (j; 0 .. amostras) soma += avaliar(cl, (j * 7919 % amostras) * (2.0 * n) / amostras * 11_760_000);
            immutable double linNs = sw.peek.total!"nsecs" / cast(double) amostras;
            JSONValue l = JSONValue(string[string].init);
            l["chaves"] = n;
            l["original_cubic_ns"] = origNs;
            l["nova_bezier_ns"] = novaNs;
            l["nova_linear_ns"] = linNs;
            l["soma"] = soma; // só para o laço não sumir
            custo ~= l;
        }
        r["custo_por_amostra"] = JSONValue(custo);
    }
    return r;
}

// --------------------------------------------------------------------------------------------
// Editor: casos de interação

enum float L = 1174, A = 380;

EditorCurvas novoEditor(size_t curvas = 4, size_t chaves = 13) {
    Curva[] cs;
    foreach (ci; 0 .. curvas) {
        Curva c;
        foreach (i; 0 .. chaves)
            c.chaves ~= ChaveCurva(quadroParaTique(i * 10, Taxa(60, 1)), (cast(long)((i + ci) % 3) - 1) * 0.5 + ci * 0.1);
        recalcularAuto(c);
        cs ~= c;
    }
    return new EditorCurvas(cs, Taxa(60, 1), L, A);
}

EntradaQuadro ev(float x, float y, bool botao, bool shift = false, bool ctrl = false, bool alt = false) {
    EntradaQuadro e;
    e.mx = x;
    e.my = y;
    e.botao = botao;
    e.shift = shift;
    e.ctrl = ctrl;
    e.alt = alt;
    return e;
}

void passo(EditorCurvas ed, EntradaQuadro e) { ed.quadro(e, L, A, new Contador); }

void clicar(EditorCurvas ed, float x, float y, bool shift = false, bool ctrl = false) {
    passo(ed, ev(x, y, true, shift, ctrl));
    passo(ed, ev(x, y, false, shift, ctrl));
}

void arrastar(EditorCurvas ed, float x0, float y0, float x1, float y1, bool shift = false, bool ctrl = false, bool alt = false) {
    passo(ed, ev(x0, y0, true, shift, ctrl, alt));
    foreach (j; 1 .. 9)
        passo(ed, ev(x0 + (x1 - x0) * j / 8, y0 + (y1 - y0) * j / 8, true, shift, ctrl, alt));
    passo(ed, ev(x1, y1, false, shift, ctrl, alt));
}

float kx(EditorCurvas ed, size_t c, size_t k) { return ed.xDe(ed.curvas[c].chaves[k].tique); }
float ky(EditorCurvas ed, size_t c, size_t k) { return ed.yDe(ed.curvas[c].chaves[k].valor, A); }

JSONValue editor() {
    JSONValue[] casos;
    void caso(string nome, bool ok, JSONValue extra = JSONValue.init) {
        JSONValue c = JSONValue(string[string].init);
        c["caso"] = nome;
        c["ok"] = ok;
        if (extra.type != JSONType.null_) c["dados"] = extra;
        casos ~= c;
    }
    immutable long tpq = Taxa(60, 1).tiquesPorQuadro;
    {
        auto ed = novoEditor();
        clicar(ed, kx(ed, 1, 3), ky(ed, 1, 3));
        immutable um = ed.selecionadas == 1 && ed.curvas[1].chaves[3].sel;
        clicar(ed, kx(ed, 2, 5), ky(ed, 2, 5), true);
        immutable soma = ed.selecionadas == 2;
        clicar(ed, kx(ed, 1, 3), ky(ed, 1, 3), false, true);
        immutable alterna = ed.selecionadas == 1 && !ed.curvas[1].chaves[3].sel;
        clicar(ed, kx(ed, 0, 0) + 40, 5);
        immutable limpa = ed.selecionadas == 0;
        caso("clique_shift_ctrl_e_vazio", um && soma && alterna && limpa);
    }
    {
        auto ed = novoEditor();
        // caixa cobrindo os quadros 25..75 de todas as curvas
        arrastar(ed, ed.xDe(25 * tpq), 2, ed.xDe(75 * tpq), A - 2);
        immutable n1 = ed.selecionadas;
        arrastar(ed, ed.xDe(95 * tpq), 2, ed.xDe(105 * tpq), A - 2, true);
        immutable n2 = ed.selecionadas;
        caso("caixa_e_caixa_com_shift", n1 == 4 * 5 && n2 == 4 * 6, JSONValue(["caixa": n1, "com_shift": n2]));
    }
    {
        auto ed = novoEditor();
        clicar(ed, kx(ed, 0, 4), ky(ed, 0, 4));
        immutable v0 = ed.curvas[0].chaves[4].valor;
        immutable float pq = cast(float)(tpq / ed.tpp);
        arrastar(ed, kx(ed, 0, 4), ky(ed, 0, 4), kx(ed, 0, 4) + 3.4f * pq, ky(ed, 0, 4) - 30);
        immutable k = ed.curvas[0].chaves[4];
        immutable bool noQuadro = k.tique == 43 * tpq;
        immutable bool subiu = isClose(k.valor - v0, 30 * ed.vpp, 1e-9);
        // Alt: tempo livre (sem prender ao quadro)
        arrastar(ed, kx(ed, 0, 4), ky(ed, 0, 4), kx(ed, 0, 4) + 0.5f * pq, ky(ed, 0, 4), false, false, true);
        immutable bool livre = ed.curvas[0].chaves[4].tique % tpq != 0;
        caso("arrastar_preso_ao_quadro_e_alt_livre", noQuadro && subiu && livre,
             JSONValue(["quadro": tiqueParaQuadro(k.tique, Taxa(60, 1)), "quadro_com_alt": tiqueParaQuadro(ed.curvas[0].chaves[4].tique, Taxa(60, 1))]));
    }
    {
        auto ed = novoEditor();
        clicar(ed, kx(ed, 0, 4), ky(ed, 0, 4));
        // passar da vizinha (quadro 50) é recusado: fica na última posição válida
        arrastar(ed, kx(ed, 0, 4), ky(ed, 0, 4), kx(ed, 0, 6) + 3, ky(ed, 0, 4));
        immutable q = tiqueParaQuadro(ed.curvas[0].chaves[4].tique, Taxa(60, 1));
        bool ordem = true;
        foreach (i; 1 .. ed.curvas[0].chaves.length) ordem &= ed.curvas[0].chaves[i].tique > ed.curvas[0].chaves[i - 1].tique;
        caso("colisao_recusada", q == 49 && ordem, JSONValue(["quadro": q]));
    }
    {
        auto ed = novoEditor();
        clicar(ed, kx(ed, 1, 6), ky(ed, 1, 6));
        auto k = ed.curvas[1].chaves[6];
        immutable float hx = ed.xDe(k.tique + k.saida.dt), hy = ed.yDe(k.valor + k.saida.dv, A);
        arrastar(ed, hx, hy, hx + 20, hy - 50);
        auto k2 = ed.curvas[1].chaves[6];
        immutable alinhada = k2.modo == ModoAlca.alinhado && isClose(k2.entrada.dv / k2.entrada.dt, k2.saida.dv / k2.saida.dt)
            && k2.entrada.dt == k.entrada.dt;
        // modo livre: a outra alça fica
        ed.definirModo(ModoAlca.livre);
        auto k3 = ed.curvas[1].chaves[6];
        immutable float ex = ed.xDe(k3.tique + k3.entrada.dt), ey = ed.yDe(k3.valor + k3.entrada.dv, A);
        arrastar(ed, ex, ey, ex - 10, ey + 60);
        auto k4 = ed.curvas[1].chaves[6];
        immutable livre = k4.modo == ModoAlca.livre && k4.saida == k3.saida && k4.entrada != k3.entrada;
        // a alça de saída não passa para trás da chave
        immutable float sx = ed.xDe(k4.tique + k4.saida.dt), sy = ed.yDe(k4.valor + k4.saida.dv, A);
        arrastar(ed, sx, sy, ed.xDe(k4.tique) - 80, sy);
        immutable naoCruza = ed.curvas[1].chaves[6].saida.dt == 0;
        caso("alca_alinhada_livre_e_sem_cruzar", alinhada && livre && naoCruza);
    }
    {
        auto ed = novoEditor();
        arrastar(ed, ed.xDe(15 * tpq), 2, ed.xDe(45 * tpq), A - 2);
        auto antes = ed.foto();
        ed.definirInterp(Interp.constante);
        size_t constantes;
        foreach (ref c; ed.curvas) foreach (ref k; c.chaves) constantes += k.interp == Interp.constante;
        immutable trocou = constantes == 4 * 3;
        immutable desfez = ed.desfazer() && ed.curvas == antes;
        caso("trocar_interpolacao_e_desfazer", trocou && desfez, JSONValue(["constantes": constantes]));
    }
    {
        auto ed = novoEditor();
        clicar(ed, kx(ed, 2, 6), ky(ed, 2, 6));
        ed.definirModo(ModoAlca.livre);
        auto k = ed.curvas[2].chaves[6];
        immutable float hx = ed.xDe(k.tique + k.saida.dt), hy = ed.yDe(k.valor + k.saida.dv, A);
        arrastar(ed, hx, hy, hx, hy - 70);
        immutable mexida = ed.curvas[2].chaves[6].saida;
        ed.definirModo(ModoAlca.automatico);
        auto c = ed.curvas[2].dup;
        recalcularAuto(c);
        immutable recalculou = ed.curvas[2].chaves[6].saida == c.chaves[6].saida && ed.curvas[2].chaves[6].saida != mexida;
        caso("modo_automatico_recalcula", recalculou);
    }
    {
        auto ed = novoEditor();
        arrastar(ed, ed.xDe(25 * tpq), 2, ed.xDe(55 * tpq), A - 2);
        auto antes = ed.foto();
        immutable n = ed.selecionadas;
        EntradaQuadro e;
        e.apagar = true;
        passo(ed, e);
        size_t total;
        foreach (ref c; ed.curvas) total += c.chaves.length;
        immutable apagou = total == 4 * 13 - n;
        immutable desfez = ed.desfazer() && ed.curvas == antes;
        immutable refez = ed.refazer() && ed.selecionadas == 0;
        caso("apagar_desfazer_refazer", apagou && desfez && refez, JSONValue(["apagadas": n]));
    }
    {
        auto ed = novoEditor();
        immutable float x = 600, y = 100;
        immutable double t0 = ed.tDe(x), v0 = ed.vDe(y, A), vpp0 = ed.vpp, tpp0 = ed.tpp;
        EntradaQuadro e = ev(x, y, false);
        e.roda = 3;
        passo(ed, e);
        immutable valor = isClose(ed.vDe(y, A), v0, 1e-12) && isClose(ed.vpp, vpp0 / 1.25 ^^ 3) && ed.tpp == tpp0;
        e.ctrl = true;
        e.roda = 2;
        passo(ed, e);
        immutable tempo = isClose(ed.tDe(x), t0, 1e-9) && isClose(ed.tpp, tpp0 / 1.25 ^^ 2);
        e.ctrl = false;
        e.shift = true;
        e.roda = -1;
        passo(ed, e);
        immutable rolou = isClose(ed.tDe(x) - t0, 64 * ed.tpp, 1e-9);
        caso("zoom_valor_tempo_e_rolagem_ancorados", valor && tempo && rolou);
    }
    {
        // cinco edições seguidas; desfazer tudo volta ao começo e refazer tudo ao fim
        auto ed = novoEditor();
        auto inicio = ed.foto();
        clicar(ed, kx(ed, 0, 2), ky(ed, 0, 2));
        arrastar(ed, kx(ed, 0, 2), ky(ed, 0, 2), kx(ed, 0, 2) + 20, ky(ed, 0, 2) + 20);
        ed.definirInterp(Interp.linear);
        ed.definirModo(ModoAlca.livre);
        clicar(ed, kx(ed, 3, 9), ky(ed, 3, 9));
        arrastar(ed, kx(ed, 3, 9), ky(ed, 3, 9), kx(ed, 3, 9) - 15, ky(ed, 3, 9) - 25);
        EntradaQuadro e;
        e.apagar = true;
        passo(ed, e);
        auto fim = ed.foto();
        immutable passos = ed.desfazerPilha.length;
        bool ok = passos == 5;
        foreach (_; 0 .. passos) ok &= ed.desfazer();
        immutable volta = mesmosDados(ed.curvas, inicio);
        foreach (_; 0 .. passos) ok &= ed.refazer();
        immutable igual = mesmosDados(ed.curvas, fim);
        caso("desfazer_e_refazer_cinco_passos", ok && volta && igual, JSONValue(["passos": passos]));
    }
    {
        // curva convertida do original: editar uma chave e voltar ao formato antigo
        ChaveLegada[] fr = [ChaveLegada(0, 0), ChaveLegada(20, 1), ChaveLegada(40, -0.5f), ChaveLegada(60, 0.25f)];
        auto c = doLegado(fr, ModoLegado.Linear, Taxa(60, 1));
        auto ed = new EditorCurvas([c], Taxa(60, 1), L, A);
        clicar(ed, kx(ed, 0, 2), ky(ed, 0, 2));
        immutable float pq = cast(float)(tpq / ed.tpp);
        arrastar(ed, kx(ed, 0, 2), ky(ed, 0, 2), kx(ed, 0, 2) + 5 * pq, ky(ed, 0, 2));
        auto ex = paraLegado(ed.curvas[0], Taxa(60, 1));
        immutable ok = ex.exata && ex.modo == ModoLegado.Linear && ex.chaves.length == 4 && ex.chaves[2].quadro == 45
            && ex.chaves[2].valor == -0.5f;
        caso("linear_editada_volta_ao_original", ok);
    }
    size_t oks;
    foreach (c; casos) oks += c["ok"].boolean;
    JSONValue r = JSONValue(string[string].init);
    r["casos"] = JSONValue(casos);
    r["aprovados"] = oks;
    r["total"] = casos.length;
    return r;
}

// --------------------------------------------------------------------------------------------

JSONValue desenho() {
    JSONValue[] cen;
    foreach (cfg; [[8, 600, 10], [32, 3600, 10], [32, 36_000, 1]]) {
        immutable size_t ncurvas = cfg[0], nchaves = cfg[1], passoQ = cfg[2];
        Curva[] cs;
        auto gen = Mt19937(8094);
        foreach (ci; 0 .. ncurvas) {
            Curva c;
            foreach (i; 0 .. nchaves) c.chaves ~= ChaveCurva(quadroParaTique(i * passoQ, Taxa(60, 1)), uniform(-1.0, 1.0, gen));
            recalcularAuto(c);
            cs ~= c;
        }
        auto ed = new EditorCurvas(cs, Taxa(60, 1), L, A);
        foreach (zoom; ["tudo", "zoom_64x"]) {
            if (zoom == "zoom_64x") {
                EntradaQuadro e;
                e.mx = L / 2;
                e.my = A / 2;
                e.ctrl = true;
                e.roda = 18.64; // 1,25^18,64 ~ 64
                ed.quadro(e, L, A, new Contador);
            }
            auto cont = new Contador;
            ed.quadro(EntradaQuadro.init, L, A, cont);
            enum rep = 20;
            // parado: as primitivas se repetem
            auto sw = StopWatch(AutoStart.yes);
            foreach (_; 0 .. rep) ed.quadro(EntradaQuadro.init, L, A, new Contador);
            immutable double parado = sw.peek.total!"usecs" / 1000.0 / rep;
            // rolando no tempo: recalcula a cada quadro
            sw.reset();
            foreach (j; 0 .. rep) {
                EntradaQuadro e;
                e.mx = L / 2;
                e.my = A / 2;
                e.shift = true;
                e.roda = j % 2 ? 0.05 : -0.05;
                ed.quadro(e, L, A, new Contador);
            }
            immutable double rolando = sw.peek.total!"usecs" / 1000.0 / rep;
            JSONValue l = JSONValue(string[string].init);
            l["curvas"] = ncurvas;
            l["chaves_por_curva"] = nchaves;
            l["quadros"] = nchaves * passoQ;
            l["vista"] = zoom;
            l["linhas"] = cont.c.linhas;
            l["losangos"] = cont.c.losangos;
            l["retangulos"] = cont.c.retangulos;
            l["ms_parado"] = parado;
            l["ms_rolando"] = rolando;
            cen ~= l;
        }
        // arrastar uma chave no meio: refaz o resumo e o desenho a cada quadro
        {
            ed.enquadrar(L, A);
            immutable size_t meio = nchaves / 2;
            immutable float x = ed.xDe(ed.curvas[0].chaves[meio].tique), y = ed.yDe(ed.curvas[0].chaves[meio].valor, A);
            ed.quadro(ev(x, y, true), L, A, new Contador);
            ed.quadro(ev(x, y, false), L, A, new Contador);
            ed.quadro(ev(x, y, true), L, A, new Contador);
            enum rep = 10;
            auto sw = StopWatch(AutoStart.yes);
            foreach (j; 0 .. rep) ed.quadro(ev(x, y - 4 - j, true), L, A, new Contador);
            immutable double arrastando = sw.peek.total!"usecs" / 1000.0 / rep;
            ed.quadro(ev(x, y - 14, false), L, A, new Contador);
            JSONValue l = JSONValue(string[string].init);
            l["curvas"] = ncurvas;
            l["chaves_por_curva"] = nchaves;
            l["vista"] = "tudo_arrastando_uma_chave";
            l["ms_arrastando"] = arrastando;
            l["selecionadas"] = ed.selecionadas;
            cen ~= l;
        }
    }
    JSONValue r = JSONValue(string[string].init);
    r["cenarios"] = JSONValue(cen);
    r["largura"] = L;
    r["altura"] = A;
    return r;
}

int main(string[] args) {
    if (args.length < 2) {
        writeln("uso: p08_curvas legado|analise|conversao|modelo|editor|desenho");
        return 2;
    }
    JSONValue r;
    switch (args[1]) {
        case "legado":
            write(args[3], legado(parseJSON(readText(args[2]))).toString());
            return 0;
        case "analise": r = analise(); break;
        case "conversao": r = conversao(); break;
        case "modelo": r = modelo(); break;
        case "editor": r = editor(); break;
        case "desenho": r = desenho(); break;
        default:
            writeln("modo desconhecido");
            return 2;
    }
    writeln(r.toPrettyString());
    return 0;
}
