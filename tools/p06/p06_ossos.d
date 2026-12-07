/**
P06: executável do protótipo de ossos. Lê um JSON com o esqueleto e os casos, escreve um JSON
com o resultado de cada quadro.

Entrada:
  {"esqueleto": {"ossos": [{"pai": -1, "origem": [x, y], "repouso": rad, "comprimento": l,
                            "limite": [min, max] ou null}, ...]},
   "casos": [{"nome": "...", "metodo": "fk" | "fabrik" | "fabrik-original" | "dois-ossos" | "ccd" |
                         "referencia",
              "cadeia": [índices], "limites": bool, "tolerancia": 0.01, "max_iter": 10,
              "dobra_invertida": false, "partida": "repouso" | "anterior" | [desvios],
              "partida_inicial": [desvios], "repeticoes": 1, "partidas_referencia": 16,
              "alvos": [[x, y], ...]          (IK)
              "poses": [[desvio por osso], ...] (fk)}]}

Saída: {"casos": [{"nome", "quadros": [{"desvios", "juntas" (origem de cada osso e a ponta da
cadeia), "iteracoes", "distancia", "alcancavel", "ns"}]}]}. `ns` é a média de `repeticoes`
execuções do mesmo quadro, a partir da mesma pose.

Com a chave "bake" no lugar de "casos", compara o skinning exato (runtime estendido) com o bake
em ligações de deformação do Inochi2D (ver `rodarBake`).

`referencia` estima o melhor alcançável com os limites: CCD e FABRIK com `max_iter` (500 por
padrão) a partir do repouso e de `partidas_referencia` poses sorteadas dentro dos limites
(gerador congruencial fixo, a mesma sequência em todo sistema); fica a de menor distância.

SPDX-License-Identifier: BSD-2-Clause
*/
module p06_ossos;

import core.time : MonoTime;
import std.conv : to;
import std.exception : enforce;
import std.file : readText, write;
import std.json;
import std.math : PI;
import std.stdio : stderr, writeln;
import ivt_ossos;
import ivt_ik_godot;
import ivt_bake;
import std.algorithm : sort;

double num(const JSONValue v) {
    switch (v.type) {
        case JSONType.float_: return v.floating;
        case JSONType.integer: return cast(double) v.integer;
        case JSONType.uinteger: return cast(double) v.uinteger;
        default: throw new Exception("número esperado");
    }
}

Vec vec(const JSONValue v) { return Vec(num(v.array[0]), num(v.array[1])); }

JSONValue jvec(Vec v) { return JSONValue([JSONValue(v.x), JSONValue(v.y)]); }

Esqueleto lerEsqueleto(const JSONValue j) {
    Esqueleto e;
    foreach (o; j["ossos"].array) {
        Osso osso;
        osso.pai = cast(int) o["pai"].integer;
        osso.origem = vec(o["origem"]);
        osso.anguloRepouso = num(o["repouso"]);
        osso.comprimento = num(o["comprimento"]);
        if (const lim = "limite" in o.object)
            if (lim.type == JSONType.array)
                osso.limite = Limite(true, num(lim.array[0]), num(lim.array[1]));
        e.ossos ~= osso;
    }
    e.validar();
    return e;
}

T get(T)(const JSONValue o, string chave, T padrao) {
    if (auto v = chave in o.object) {
        static if (is(T == bool)) return v.boolean;
        else static if (is(T == int)) return cast(int) v.integer;
        else static if (is(T == double)) return num(*v);
        else static if (is(T == string)) return v.str;
    }
    return padrao;
}

JSONValue rodarCaso(const Esqueleto e, const JSONValue c) {
    immutable metodo = c["metodo"].str;
    size_t[] cadeia;
    if (auto ca = "cadeia" in c.object)
        foreach (x; ca.array)
            cadeia ~= cast(size_t) x.integer;
    immutable limites = get!bool(c, "limites", false);
    immutable tol = get!double(c, "tolerancia", 0.01);
    immutable maxIt = get!int(c, "max_iter", 10);
    immutable invertida = get!bool(c, "dobra_invertida", false);
    auto repouso = new double[e.ossos.length];
    repouso[] = 0; // double nasce NaN em D
    bool anterior = false;
    double[] partidaFixa = repouso;
    if (auto pa = "partida" in c.object) {
        if (pa.type == JSONType.string)
            anterior = pa.str == "anterior";
        else {
            partidaFixa = [];
            foreach (x; pa.array)
                partidaFixa ~= num(x);
            enforce(partidaFixa.length == e.ossos.length, "partida: um desvio por osso");
        }
    }
    immutable nPartidas = get!int(c, "partidas_referencia", 16);
    immutable repeticoes = get!int(c, "repeticoes", 1);
    enforce(repeticoes >= 1, "repeticoes >= 1");

    auto pose = new double[e.ossos.length];
    pose[] = 0;
    if (auto pi = "partida_inicial" in c.object) { // pose antes do primeiro quadro, com "anterior"
        foreach (i, x; pi.array)
            pose[i] = num(x);
    }
    JSONValue[] quadros;

    // Gerador congruencial (Numerical Recipes), para sortear partidas iguais em todo sistema.
    ResultadoIk referencia(const double[] partida, Vec alvo) {
        immutable it = get!int(c, "max_iter", 500);
        uint estado = 12_345;
        double sorteio() {
            estado = estado * 1_664_525u + 1_013_904_223u;
            return estado / 4_294_967_296.0;
        }
        ResultadoIk melhor;
        melhor.distancia = double.infinity;
        foreach (k; 0 .. nPartidas + 1) {
            auto p = partida.dup;
            if (k > 0)
                foreach (i, ref d; p) {
                    const lim = e.ossos[i].limite;
                    immutable lo = (limites && lim.ativo) ? lim.minimo : -PI;
                    immutable hi = (limites && lim.ativo) ? lim.maximo : PI;
                    d = lo + (hi - lo) * sorteio();
                }
            foreach (r; [ccd(e, p, cadeia, alvo, limites, 1e-9, it), fabrik(e, p, cadeia, alvo, limites, 1e-9, it)])
                if (r.distancia < melhor.distancia)
                    melhor = r;
        }
        return melhor;
    }

    ResultadoIk resolver(const double[] partida, Vec alvo) {
        switch (metodo) {
            case "fabrik": return fabrik(e, partida, cadeia, alvo, limites, tol, maxIt);
            case "fabrik-original": return fabrik(e, partida, cadeia, alvo, limites, tol, maxIt, true);
            case "ccd": return ccd(e, partida, cadeia, alvo, limites, tol, maxIt);
            case "referencia": return referencia(partida, alvo);
            case "dois-ossos":
                enforce(cadeia.length == 2, "dois-ossos usa uma cadeia de 2");
                return doisOssos(e, partida, cadeia[0], cadeia[1], alvo, invertida, limites);
            default: throw new Exception("método desconhecido: " ~ metodo);
        }
    }

    JSONValue quadro(const double[] desvios, int it, double dist, bool alc, double ns) {
        auto q = e.fk(desvios);
        JSONValue[] juntas, ds;
        foreach (i, o; e.ossos)
            juntas ~= jvec(q[i].posicao);
        if (cadeia.length)
            juntas ~= jvec(q[cadeia[$ - 1]].ponta(e.ossos[cadeia[$ - 1]].comprimento));
        foreach (d; desvios)
            ds ~= JSONValue(d);
        JSONValue r = ["desvios": JSONValue(ds), "juntas": JSONValue(juntas)];
        r["iteracoes"] = it;
        r["distancia"] = dist;
        r["alcancavel"] = alc;
        r["ns"] = ns;
        return r;
    }

    if (metodo == "fk") {
        foreach (p; c["poses"].array) {
            double[] d;
            foreach (x; p.array)
                d ~= num(x);
            immutable t0 = MonoTime.currTime;
            foreach (_; 0 .. repeticoes)
                cast(void) e.fk(d);
            immutable ns = (MonoTime.currTime - t0).total!"nsecs" / cast(double) repeticoes;
            quadros ~= quadro(d, 0, 0, true, ns);
        }
    } else {
        foreach (a; c["alvos"].array) {
            const alvo = vec(a);
            const partida = anterior ? pose.dup : partidaFixa;
            ResultadoIk r;
            immutable t0 = MonoTime.currTime;
            foreach (_; 0 .. repeticoes)
                r = resolver(partida, alvo);
            immutable ns = (MonoTime.currTime - t0).total!"nsecs" / cast(double) repeticoes;
            pose = r.desvios.dup;
            quadros ~= quadro(r.desvios, r.iteracoes, r.distancia, r.alcancavel, ns);
        }
    }
    JSONValue saida = ["nome": JSONValue(c["nome"].str)];
    saida["quadros"] = JSONValue(quadros);
    return saida;
}

/**
Bake contra skinning exato. Entrada "bake":
  {"vertices": [[x, y]], "indices": [...], "pesos": [[um por osso]],
   "parametros": [{"osso": i, "min": rad, "max": rad}],       (o 1º e o 2º formam a grade 2D)
   "variantes": [{"nome", "tipo": "1d" | "2d+1d", "chaves": K ímpar, "cubico": bool}],
   "amostras": {"conjunto": [[valor de cada parâmetro, rad]]}, "repeticoes_tempo": 20}
Cada parâmetro gira um osso. Chaves igualmente espaçadas; cada chave guarda o deslocamento
do skinning exato naquela pose menos o repouso: "1d" é uma ligação por parâmetro, com os
outros no neutro (0); "2d+1d" junta os dois primeiros numa grade K x K e o terceiro em 1D.
O runtime soma as ligações. Saída: por variante e amostra, [erro máx., erro p95, invertidos,
razão de área]; as mesmas medidas da pose exata; bytes das chaves (2 floats por vértice);
tempo do skinning e de cada variante; e os vértices da primeira amostra, para conferência.
*/
JSONValue rodarBake(const Esqueleto e, const JSONValue b) {
    Vec[] repouso;
    foreach (v; b["vertices"].array)
        repouso ~= vec(v);
    int[] indices;
    foreach (x; b["indices"].array)
        indices ~= cast(int) x.integer;
    double[][] pesos;
    foreach (linha; b["pesos"].array) {
        double[] w;
        foreach (x; linha.array)
            w ~= num(x);
        enforce(w.length == e.ossos.length, "um peso por osso");
        pesos ~= w;
    }
    enforce(pesos.length == repouso.length, "um vetor de pesos por vértice");
    struct Param { size_t osso; double lo, hi; }
    Param[] params;
    foreach (p; b["parametros"].array)
        params ~= Param(cast(size_t) p["osso"].integer, num(p["min"]), num(p["max"]));
    enforce(params.length == 3, "três parâmetros");
    immutable repeticoes = get!int(b, "repeticoes_tempo", 20);

    auto zero = new double[e.ossos.length];
    zero[] = 0;
    const quadroRepouso = e.fk(zero);

    Vec[] exata(const double[] valores) {
        auto d = zero.dup;
        foreach (k, p; params)
            d[p.osso] += valores[k];
        return lbs(repouso, pesos, quadroRepouso, e.fk(d));
    }

    Vec[] desloc(const double[] valores) {
        auto m = exata(valores);
        foreach (i; 0 .. m.length)
            m[i] = m[i] - repouso[i];
        return m;
    }

    double[] eixo(size_t k) {
        auto a = new double[k];
        foreach (j; 0 .. k)
            a[j] = j / cast(double)(k - 1);
        return a;
    }

    double valorChave(size_t p, size_t j, size_t k) { return params[p].lo + (params[p].hi - params[p].lo) * j / cast(double)(k - 1); }
    double normalizar(size_t p, double v) { return (v - params[p].lo) / (params[p].hi - params[p].lo); }

    struct Variante { string nome; Ligacao[] ligacoes; size_t[][] usa; size_t chaves; }
    Variante[] variantes;
    foreach (vj; b["variantes"].array) {
        Variante var;
        var.nome = vj["nome"].str;
        immutable k = cast(size_t) vj["chaves"].integer;
        enforce(k >= 3 && k % 2 == 1, "chaves: ímpar, >= 3 (o neutro precisa ser chave)");
        immutable cub = vj["cubico"].boolean;
        immutable tipo = vj["tipo"].str;
        Ligacao uma(size_t p) {
            Ligacao l;
            l.eixoX = eixo(k);
            l.cubico = cub;
            foreach (j; 0 .. k) {
                auto v = new double[3];
                v[] = 0;
                v[p] = valorChave(p, j, k);
                l.valores ~= [desloc(v)];
            }
            return l;
        }
        if (tipo == "1d") {
            foreach (p; 0 .. 3) {
                var.ligacoes ~= uma(p);
                var.usa ~= [p];
            }
            var.chaves = 3 * k;
        } else {
            enforce(tipo == "2d+1d", "tipo: 1d ou 2d+1d");
            Ligacao l;
            l.eixoX = eixo(k);
            l.eixoY = eixo(k);
            l.cubico = cub;
            foreach (i; 0 .. k) {
                Vec[][] coluna;
                foreach (j; 0 .. k)
                    coluna ~= desloc([valorChave(0, i, k), valorChave(1, j, k), 0.0]);
                l.valores ~= coluna;
            }
            var.ligacoes = [l, uma(2)];
            var.usa = [[0, 1], [2]];
            var.chaves = k * k + k;
        }
        variantes ~= var;
    }

    Vec[] avaliar(const Variante var, const double[] valores) {
        auto s = new Vec[repouso.length];
        foreach (i; 0 .. s.length)
            s[i] = repouso[i];
        foreach (li, l; var.ligacoes) {
            const u = var.usa[li];
            somar(l, normalizar(u[0], valores[u[0]]), u.length > 1 ? normalizar(u[1], valores[u[1]]) : 0, s);
        }
        return s;
    }

    JSONValue linha(Medida m) {
        return JSONValue([JSONValue(m.erroMax), JSONValue(m.erroP95), JSONValue(m.invertidos), JSONValue(m.razaoArea)]);
    }

    JSONValue[string] exatas;
    JSONValue[string] porVariante;
    double[] tempoExata;
    double[][string] tempoVar;
    JSONValue conferencia;
    bool conferido = false;
    foreach (conjunto, amostras; b["amostras"].object) {
        enforce(conjunto != "chaves" && conjunto != "bytes" && conjunto != "ns_mediana", "nome de conjunto reservado: " ~ conjunto);
        JSONValue[] linhasExata;
        JSONValue[][string] linhasVar;
        foreach (aj; amostras.array) {
            double[] valores;
            foreach (x; aj.array)
                valores ~= num(x);
            auto t0 = MonoTime.currTime;
            Vec[] ex;
            foreach (_; 0 .. repeticoes)
                ex = exata(valores);
            tempoExata ~= (MonoTime.currTime - t0).total!"nsecs" / cast(double) repeticoes;
            linhasExata ~= linha(medir(repouso, indices, ex, ex));
            JSONValue[string] confVar;
            foreach (var; variantes) {
                t0 = MonoTime.currTime;
                Vec[] bk;
                foreach (_; 0 .. repeticoes)
                    bk = avaliar(var, valores);
                tempoVar[var.nome] ~= (MonoTime.currTime - t0).total!"nsecs" / cast(double) repeticoes;
                linhasVar[var.nome] ~= linha(medir(repouso, indices, bk, ex));
                if (!conferido) {
                    JSONValue[] vs;
                    foreach (v; bk)
                        vs ~= jvec(v);
                    confVar[var.nome] = JSONValue(vs);
                }
            }
            if (!conferido) {
                JSONValue[] vs, va;
                foreach (v; ex)
                    vs ~= jvec(v);
                foreach (x; valores)
                    va ~= JSONValue(x);
                conferencia = JSONValue(["conjunto": JSONValue(conjunto), "valores": JSONValue(va), "exata": JSONValue(vs)]);
                conferencia["variantes"] = JSONValue(confVar);
                conferido = true;
            }
        }
        exatas[conjunto] = JSONValue(linhasExata);
        foreach (nome, ls; linhasVar) {
            if (nome !in porVariante)
                porVariante[nome] = JSONValue(cast(JSONValue[string]) null);
            porVariante[nome][conjunto] = JSONValue(ls);
        }
    }

    double mediana(double[] v) {
        auto o = v.dup;
        sort(o);
        return o.length ? o[o.length / 2] : 0;
    }

    foreach (var; variantes) {
        porVariante[var.nome]["chaves"] = var.chaves;
        porVariante[var.nome]["bytes"] = var.chaves * repouso.length * 2 * 4;
        porVariante[var.nome]["ns_mediana"] = mediana(tempoVar[var.nome]);
    }
    JSONValue saida = ["exata": JSONValue(exatas)];
    saida["variantes"] = JSONValue(porVariante);
    // Exportação para conferir a réplica no SDK (ação avaliar_parametros do build de automação):
    // as ligações de cada variante pedida e os vértices que a réplica dá em cada amostra.
    if (auto ex = "exportar" in b.object) {
        immutable conjunto = (*ex)["conjunto"].str;
        double[][] amostras;
        foreach (aj; b["amostras"][conjunto].array) {
            double[] valores;
            foreach (x; aj.array)
                valores ~= num(x);
            amostras ~= valores;
        }
        JSONValue[string] vars;
        foreach (nomeJ; (*ex)["variantes"].array) {
            foreach (var; variantes) {
                if (var.nome != nomeJ.str)
                    continue;
                JSONValue[] ligs;
                foreach (li, l; var.ligacoes) {
                    JSONValue[] usa, ex2, ey, vx;
                    foreach (u; var.usa[li]) usa ~= JSONValue(u);
                    foreach (x; l.eixoX) ex2 ~= JSONValue(x);
                    foreach (y; l.eixoY) ey ~= JSONValue(y);
                    foreach (col; l.valores) {
                        JSONValue[] vy;
                        foreach (chave; col) {
                            JSONValue[] vs;
                            foreach (d; chave) vs ~= jvec(d);
                            vy ~= JSONValue(vs);
                        }
                        vx ~= JSONValue(vy);
                    }
                    JSONValue lj = ["usa": JSONValue(usa), "eixoX": JSONValue(ex2), "eixoY": JSONValue(ey), "valores": JSONValue(vx)];
                    lj["cubico"] = l.cubico;
                    ligs ~= lj;
                }
                JSONValue[] avals;
                foreach (valores; amostras) {
                    JSONValue[] vs;
                    foreach (v; avaliar(var, valores)) vs ~= jvec(v);
                    avals ~= JSONValue(vs);
                }
                vars[var.nome] = JSONValue(["ligacoes": JSONValue(ligs), "avaliacoes": JSONValue(avals)]);
            }
        }
        JSONValue[] am;
        foreach (valores; amostras) {
            JSONValue[] va;
            foreach (x; valores) va ~= JSONValue(x);
            am ~= JSONValue(va);
        }
        JSONValue exp = ["conjunto": JSONValue(conjunto), "amostras": JSONValue(am)];
        exp["variantes"] = JSONValue(vars);
        saida["exportacao"] = exp;
    }
    saida["ns_exata_mediana"] = mediana(tempoExata);
    saida["vertices"] = repouso.length;
    saida["conferencia"] = conferencia;
    return saida;
}

int main(string[] args) {
    if (args.length != 3) {
        stderr.writeln("uso: p06_ossos entrada.json saida.json");
        return 2;
    }
    const entrada = parseJSON(readText(args[1]));
    const e = lerEsqueleto(entrada["esqueleto"]);
    if (auto b = "bake" in entrada.object) {
        JSONValue r = ["bake": rodarBake(e, *b)];
        write(args[2], r.toString);
        return 0;
    }
    JSONValue[] casos;
    foreach (c; entrada["casos"].array)
        casos ~= rodarCaso(e, c);
    JSONValue saida = ["casos": JSONValue(casos)];
    write(args[2], saida.toString);
    return 0;
}
