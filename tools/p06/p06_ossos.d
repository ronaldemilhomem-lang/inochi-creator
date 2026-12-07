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

int main(string[] args) {
    if (args.length != 3) {
        stderr.writeln("uso: p06_ossos entrada.json saida.json");
        return 2;
    }
    const entrada = parseJSON(readText(args[1]));
    const e = lerEsqueleto(entrada["esqueleto"]);
    JSONValue[] casos;
    foreach (c; entrada["casos"].array)
        casos ~= rodarCaso(e, c);
    JSONValue saida = ["casos": JSONValue(casos)];
    write(args[2], saida.toString);
    return 0;
}
