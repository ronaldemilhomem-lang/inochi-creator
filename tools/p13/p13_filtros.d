/**
P13: roda os filtros de tools/p13/ivt_filtros.d sobre séries, e mede o custo de cada um.

    p13_filtros <trabalho.json> <saida.json>

trabalho.json: {"series": [{"id", "t": [segundos], "x": [valor ou null]}],
                "filtros": [{"id", "tipo", ...parâmetros}]}
saida.json:    {"saidas": {id_serie: {id_filtro: [valores]}}, "ns_por_amostra": {tipo: ns}}

Tipos: nenhum; original (nivel, lo, hi); mmea (tau); um_euro (min_corte, beta, corte_d);
amortecido (tempo); kalman (q, r).

SPDX-License-Identifier: BSD-2-Clause
*/
module p13_filtros;

import core.time : MonoTime;
import ivt_filtros;
import std.file : read, write;
import std.json;
import std.math : isNaN, sin;

double num(JSONValue v) {
    if (v.type == JSONType.integer) return v.integer;
    if (v.type == JSONType.uinteger) return v.uinteger;
    if (v.type == JSONType.null_) return double.nan;
    return v.floating;
}

Filtro criar(JSONValue f) {
    double p(string k, double padrao) {
        return (k in f.object) ? num(f[k]) : padrao;
    }
    switch (f["tipo"].str) {
    case "nenhum":
        return new Nenhum;
    case "original":
        return new Original(cast(int) p("nivel", 5), p("lo", 0), p("hi", 1));
    case "mmea":
        return new Mmea(p("tau", 0.1));
    case "um_euro":
        return new UmEuro(p("min_corte", 1), p("beta", 0), p("corte_d", 1));
    case "amortecido":
        return new AmortecidoCritico(p("tempo", 0.1));
    case "kalman":
        return new KalmanVelocidade(p("q", 10), p("r", 1));
    default:
        throw new Exception("filtro desconhecido: " ~ f["tipo"].str);
    }
}

int main(string[] args) {
    auto trab = parseJSON(cast(string) read(args[1]));
    JSONValue saidas = JSONValue(string[string].init);
    foreach (s; trab["series"].array) {
        auto t = s["t"].array, x = s["x"].array;
        JSONValue porFiltro = JSONValue(string[string].init);
        foreach (f; trab["filtros"].array) {
            auto filtro = criar(f);
            JSONValue[] y;
            y.reserve(x.length);
            foreach (i; 0 .. x.length) {
                immutable dt = i == 0 ? 1.0 / 30 : num(t[i]) - num(t[i - 1]);
                immutable v = filtro.filtrar(num(x[i]), dt);
                y ~= isNaN(v) ? JSONValue(null) : JSONValue(v);
            }
            porFiltro[f["id"].str] = JSONValue(y);
        }
        saidas[s["id"].str] = porFiltro;
    }
    // custo: um milhão de amostras por tipo, com o primeiro filtro de cada tipo
    JSONValue custo = JSONValue(string[string].init);
    bool[string] visto;
    foreach (f; trab["filtros"].array) {
        immutable tipo = f["tipo"].str;
        if (tipo in visto) continue;
        visto[tipo] = true;
        auto filtro = criar(f);
        enum N = 1_000_000;
        double soma = 0;
        auto t0 = MonoTime.currTime;
        foreach (i; 0 .. N) soma += filtro.filtrar(10 * sin(i * 0.01) + (i % 13) * 0.01, 1.0 / 60);
        immutable ns = (MonoTime.currTime - t0).total!"nsecs" / cast(double) N;
        custo[tipo] = soma == 0.5 ? -1 : ns;   // usa a soma para o otimizador não sumir com o laço
    }
    JSONValue o = JSONValue(string[string].init);
    o["saidas"] = saidas;
    o["ns_por_amostra"] = custo;
    write(args[2], o.toString);
    return 0;
}
