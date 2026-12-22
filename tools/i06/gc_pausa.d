/*
    I06 (rascunho): quanto o coletor de lixo do D para o laço de quadros.

    Simula o editor: um heap vivo que cresce (o modelo, desfazer, texturas em memória) e um
    lixo pequeno por quadro (texto da interface, listas temporárias). Mede o maior intervalo
    entre quadros e as pausas do GC (GC.profileStats), para cada tamanho de heap e cada forma
    de guardar os dados vivos.

    Saída: uma linha JSON por caso.
    SPDX-License-Identifier: BSD-2-Clause
*/
import core.memory : GC;
import core.time : MonoTime, Duration;
import std.stdio : writefln;
import std.conv : to;

final class No {
    No prox;
    float[8] dados;
    string nome;
}

void main(string[] args) {
    size_t[] tamanhosMB = [32, 128, 384];
    string[] formas = ["ponteiros", "sem_ponteiros"];
    int quadros = args.length > 1 ? args[1].to!int : 2000;
    size_t lixoPorQuadro = 256 * 1024; // bytes de lixo por quadro
    foreach (forma; formas) foreach (mb; tamanhosMB) {
        // heap vivo
        No[] nos;
        float[][] blocos;
        size_t alvo = mb * 1024 * 1024;
        if (forma == "ponteiros") {
            // objetos pequenos ligados (como nós, parâmetros e histórico): o GC tem de varrer tudo
            size_t n = alvo / (__traits(classInstanceSize, No) + 16);
            nos.reserve(n);
            No ant;
            foreach (i; 0 .. n) { auto x = new No; x.prox = ant; ant = x; nos ~= x; }
        } else {
            // o mesmo tamanho em blocos de números (vértices, pixels): o GC não varre o conteúdo
            foreach (i; 0 .. alvo / (256 * 1024)) blocos ~= new float[](64 * 1024);
        }
        GC.collect();
        // uma coleta inteira com esse heap vivo = o tamanho de uma pausa automática
        auto c0 = MonoTime.currTime;
        GC.collect();
        auto coleta = MonoTime.currTime - c0;
        auto antes = GC.profileStats();
        Duration pior;
        Duration[] ints;
        auto t = MonoTime.currTime;
        foreach (q; 0 .. quadros) {
            // lixo do quadro
            size_t feito = 0;
            while (feito < lixoPorQuadro) { auto s = new char[](96); s[0] = cast(char) q; feito += 96; }
            auto agora = MonoTime.currTime;
            auto d = agora - t;
            t = agora;
            ints ~= d;
            if (d > pior) pior = d;
        }
        auto depois = GC.profileStats();
        import std.algorithm : sort;
        auto ord = ints.dup; ord.sort();
        writefln(`{"forma": "%s", "heap_mb": %d, "quadros": %d, "coleta_ms": %.2f, "coletas": %d, "pausa_total_ms": %.1f, "intervalo_p50_ms": %.3f, "intervalo_max_ms": %.2f}`,
            forma, mb, quadros, coleta.total!"usecs" / 1000.0, depois.numCollections - antes.numCollections,
            (depois.totalPauseTime - antes.totalPauseTime).total!"usecs" / 1000.0,
            ord[ord.length / 2].total!"usecs" / 1000.0, pior.total!"usecs" / 1000.0);
        nos = null; blocos = null;
        GC.collect(); GC.minimize();
    }
}
