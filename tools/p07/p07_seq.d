/**
P07: executável de medida do protótipo do sequenciador (sem interface).

  p07_seq saida.json

Mede, com o mesmo código que o build de automação desenha no editor:
- tempo: para cada FPS, a taxa reconhecida a partir do timestep em float do editor, a ida e volta
  quadro -> tique -> quadro em 10 minutos, e a posição na reprodução a 30, 60, 75, 144 e 240 Hz
  calculada do tempo total (sem somar passos);
- desenho: primitivas e tempo por quadro nas mesmas animações medidas no painel original, em três
  zooms (o padrão de 16 px por quadro, tudo na tela e o máximo);
- interação: roteiros de clique, Shift, Ctrl, caixa, mover muitas chaves, colisão, zoom e
  Delete, com o resultado esperado de cada um;
- exportação: chaves fora do quadro levadas ao formato original.

SPDX-License-Identifier: BSD-2-Clause
*/
module p07_seq;

import core.time : MonoTime;
import std.algorithm : max, min, sort;
import std.file : write;
import std.json;
import std.math : abs, round;
import std.random : Mt19937, uniform;
import ivt_sequenciador;

JSONValue tempo() {
    immutable double[] fpsLista = [12, 23.976, 24, 25, 29.97, 30, 48, 50, 60, 120];
    immutable long[] taxas = [30, 60, 75, 144, 240];
    JSONValue[] linhas;
    foreach (fps; fpsLista) {
        immutable float ts = 1.0 / cast(float) fps; // como a janela de animação do editor
        const t = taxaDoTimestep(ts);
        immutable long quadros = cast(long)(600 * t.fps);
        long idaVoltaErrada = 0;
        foreach (q; 0 .. quadros + 1)
            if (tiqueParaQuadro(quadroParaTique(q, t), t) != q) ++idaVoltaErrada;
        JSONValue[] reproducao;
        foreach (r; taxas) {
            // o relógio é o tempo total do aplicativo em tiques (inteiro), não a soma de passos em float
            double erroMax = 0;
            long errados = 0;
            immutable long passos = 600 * r;
            for (long k = r; k <= passos; k += r) {
                immutable long tiques = k * TIQUES_POR_SEGUNDO / r;
                immutable double hq = tiqueParaQuadro(tiques, t);
                immutable double exato = (cast(double) k / r) * t.fps;
                erroMax = max(erroMax, abs(hq - exato));
                if (cast(long) round(hq) != cast(long) round(exato)) ++errados;
            }
            JSONValue rr = ["taxa_app": JSONValue(r)];
            rr["erro_quadro_max"] = erroMax;
            rr["quadros_errados"] = errados;
            reproducao ~= rr;
        }
        JSONValue l = ["fps": JSONValue(fps)];
        l["taxa"] = JSONValue([JSONValue(t.num), JSONValue(t.den)]);
        l["tiques_por_quadro"] = t.tiquesPorQuadro;
        l["exata"] = t.exata;
        l["quadros_testados"] = quadros + 1;
        l["ida_volta_errada"] = idaVoltaErrada;
        l["reproducao"] = JSONValue(reproducao);
        linhas ~= l;
    }
    return JSONValue(linhas);
}

Sequenciador animacao(int trilhas, long quadros, Taxa t, int chavesPorTrilha) {
    Trilha[] ts;
    foreach (i; 0 .. trilhas) {
        Trilha tr;
        foreach (k; 0 .. chavesPorTrilha)
            tr.chaves ~= Chave(quadroParaTique(chavesPorTrilha > 1 ? k * (quadros - 1) / (chavesPorTrilha - 1) : 0, t), k % 2);
        ts ~= tr;
    }
    return new Sequenciador(ts, t, quadroParaTique(quadros - 1, t));
}

JSONValue desenho() {
    struct Caso { int trilhas; long quadros; long fps; int chaves; }
    immutable Caso[] casos = [Caso(1, 600, 60, 10), Caso(8, 600, 60, 10), Caso(8, 3600, 60, 60), Caso(8, 36_000, 60, 600),
                              Caso(32, 36_000, 60, 600), Caso(8, 72_000, 120, 600), Caso(32, 36_000, 60, 36_000)];
    enum float LARGURA = 1174, ALTURA = 72 * 4;
    JSONValue[] linhas;
    foreach (c; casos) {
        foreach (zoomNome; ["padrao", "tudo", "maximo"]) {
            auto s = animacao(c.trilhas, c.quadros, Taxa(c.fps, 1), c.chaves);
            if (zoomNome == "tudo") s.tpp = s.duracao / (LARGURA * 0.98);
            if (zoomNome == "maximo") s.tpp = s.taxa.tiquesPorQuadro / 64.0;
            auto cont = new Contador;
            double[] ms;
            foreach (_; 0 .. 30) {
                cont.c = Contagem.init;
                immutable t0 = MonoTime.currTime;
                s.quadro(EntradaQuadro.init, LARGURA, ALTURA, cont);
                ms ~= (MonoTime.currTime - t0).total!"nsecs" / 1e6;
            }
            sort(ms);
            JSONValue l = ["zoom": JSONValue(zoomNome)];
            l["trilhas"] = c.trilhas;
            l["quadros"] = c.quadros;
            l["fps"] = c.fps;
            l["chaves_por_trilha"] = c.chaves;
            l["linhas"] = cont.c.linhas;
            l["losangos"] = cont.c.losangos;
            l["retangulos"] = cont.c.retangulos;
            l["ms_mediana"] = ms[$ / 2];
            l["ms_max"] = ms[$ - 1];
            linhas ~= l;
        }
    }
    return JSONValue(linhas);
}

EntradaQuadro em(float x, float y, bool botao, bool shift = false, bool ctrl = false, bool alt = false) {
    EntradaQuadro e;
    e.mx = x;
    e.my = y;
    e.botao = botao;
    e.shift = shift;
    e.ctrl = ctrl;
    e.alt = alt;
    return e;
}

JSONValue interacao() {
    enum float L = 1174, A = 26 * 8;
    JSONValue[] r;
    void caso(string nome, bool ok, JSONValue extra = JSONValue.init) {
        JSONValue j = ["caso": JSONValue(nome)];
        j["ok"] = ok;
        if (extra.type != JSONType.null_) j["dados"] = extra;
        r ~= j;
    }
    auto c = new Contador;
    // 8 trilhas, 600 quadros, uma chave a cada 10 quadros
    auto s = animacao(8, 601, Taxa(60, 1), 61);
    float xq(long q) { return s.xDe(quadroParaTique(q, s.taxa)); }
    float yt(int t) { return t * s.alturaTrilha + 13; }
    void clique(float x, float y, bool shift = false, bool ctrl = false) {
        s.quadro(em(x, y, true, shift, ctrl), L, A, c);
        s.quadro(em(x, y, false, shift, ctrl), L, A, c);
    }
    clique(xq(20), yt(0));
    caso("clique seleciona uma chave", s.selecionadas == 1 && s.trilhas[0].chaves[2].selecionada);
    clique(xq(30), yt(1), true);
    caso("Shift soma", s.selecionadas == 2);
    clique(xq(30), yt(1), false, true);
    caso("Ctrl alterna", s.selecionadas == 1);
    clique(xq(25), yt(3));
    caso("clique no vazio limpa", s.selecionadas == 0);
    // caixa no vazio: trilhas 2 a 5, dos quadros 5 a 65 -> 4 trilhas x 6 chaves (10 a 60)
    s.quadro(em(xq(5), yt(2) - 10, true), L, A, c);
    s.quadro(em(xq(65), yt(5) + 10, true), L, A, c);
    s.quadro(em(xq(65), yt(5) + 10, false), L, A, c);
    caso("caixa entre trilhas", s.selecionadas == 24, JSONValue(s.selecionadas));
    // mover as 24 por 4,4 quadros -> 4 (presas ao quadro), em 44 quadros de arraste
    immutable float pq = cast(float)(s.taxa.tiquesPorQuadro / s.tpp);
    double[] msMover;
    {
        immutable float x0 = xq(30);
        s.quadro(em(x0, yt(2), true), L, A, c);
        foreach (passo; 1 .. 45) {
            immutable t0 = MonoTime.currTime;
            s.quadro(em(x0 + passo * 0.1f * pq, yt(2), true), L, A, c);
            msMover ~= (MonoTime.currTime - t0).total!"nsecs" / 1e6;
        }
        s.quadro(em(x0 + 4.4f * pq, yt(2), false), L, A, c);
    }
    bool movidas = true;
    foreach (ti; 2 .. 6)
        foreach (k; 1 .. 7)
            movidas = movidas && s.trilhas[ti].chaves[k].tique == quadroParaTique(k * 10 + 4, s.taxa);
    immutable bool outras = s.trilhas[1].chaves[1].tique == quadroParaTique(10, s.taxa)
        && s.trilhas[2].chaves[0].tique == 0 && s.trilhas[2].chaves[7].tique == quadroParaTique(70, s.taxa);
    sort(msMover);
    caso("mover 24 chaves de 4 trilhas, presas ao quadro", movidas && outras,
         JSONValue(["ms_mediana": JSONValue(msMover[$ / 2]), "ms_max": JSONValue(msMover[$ - 1])]));
    // colisão: +6 leva a chave do quadro 64 para 70, onde há chave não selecionada
    {
        immutable float x0 = xq(34);
        s.quadro(em(x0, yt(2), true), L, A, c);
        s.quadro(em(x0 + 5 * pq, yt(2), true), L, A, c);
        s.quadro(em(x0 + 6 * pq, yt(2), true), L, A, c);
        s.quadro(em(x0 + 6 * pq, yt(2), false), L, A, c);
    }
    caso("colisão recusada, fica no último passo válido", s.trilhas[2].chaves[6].tique == quadroParaTique(69, s.taxa),
         JSONValue(tiqueParaQuadro(s.trilhas[2].chaves[6].tique, s.taxa)));
    // Alt: meio quadro para trás (19 -> 18,5)
    {
        immutable float x0 = xq(39);
        s.quadro(em(x0, yt(2), true, false, false, true), L, A, c);
        s.quadro(em(x0 - 0.5f * pq, yt(2), true, false, false, true), L, A, c);
        s.quadro(em(x0 - 0.5f * pq, yt(2), false, false, false, true), L, A, c);
    }
    caso("Alt solta do quadro", abs(tiqueParaQuadro(s.trilhas[2].chaves[1].tique, s.taxa) - 18.5) < 1e-3,
         JSONValue(tiqueParaQuadro(s.trilhas[2].chaves[1].tique, s.taxa)));
    // zoom ancorado, 5 entalhes para dentro e 5 para fora, em dois pontos
    {
        double maior = 0;
        foreach (x; [100.0f, 900.0f]) {
            immutable antes = s.tiqueDe(x);
            foreach (sinal; [1, -1])
                foreach (_; 0 .. 5) {
                    auto e = em(x, yt(1), false, false, true);
                    e.roda = sinal;
                    s.quadro(e, L, A, c);
                    maior = max(maior, abs(s.tiqueDe(x) - antes) / s.tpp);
                }
        }
        caso("zoom ancorado no cursor (desvio em px)", maior < 1e-3, JSONValue(maior));
    }
    // Delete
    {
        EntradaQuadro e;
        e.apagar = true;
        s.quadro(e, L, A, c);
        caso("Delete apaga as 24 selecionadas", s.trilhas[3].chaves.length == 55 && s.trilhas[1].chaves.length == 61
             && s.selecionadas == 0);
    }
    // muitas chaves: 32 trilhas x 600 chaves, todas menos a última de cada trilha, mover 1 quadro
    {
        auto g = animacao(32, 36_000, Taxa(60, 1), 600);
        foreach (ref t; g.trilhas)
            foreach (i, ref k; t.chaves)
                k.selecionada = i + 1 < t.chaves.length;
        immutable long antes = g.trilhas[31].chaves[598].tique;
        immutable float pq2 = cast(float)(g.taxa.tiquesPorQuadro / g.tpp);
        immutable float x0 = g.xDe(g.trilhas[0].chaves[1].tique);
        g.quadro(em(x0, 13, true), L, A, c);
        g.quadro(em(x0 + 4, 13, true), L, A, c);
        immutable t0 = MonoTime.currTime;
        g.quadro(em(x0 + pq2, 13, true), L, A, c);
        immutable ms = (MonoTime.currTime - t0).total!"nsecs" / 1e6;
        g.quadro(em(x0 + pq2, 13, false), L, A, c);
        caso("mover 19.168 chaves de uma vez", g.trilhas[31].chaves[598].tique == antes + g.taxa.tiquesPorQuadro,
             JSONValue(["ms": JSONValue(ms)]));
    }
    return JSONValue(r);
}

JSONValue exportacao() {
    // chaves em posições sorteadas fora do quadro, em 23,976 FPS, levadas a quadros inteiros
    auto gen = Mt19937(707);
    auto t = Taxa(24000, 1001);
    Trilha[] ts;
    foreach (i; 0 .. 8) {
        Trilha tr;
        long[] tiques;
        foreach (_; 0 .. 500)
            tiques ~= uniform(0L, quadroParaTique(14_386, t), gen);
        sort(tiques);
        long ultimo = -1;
        foreach (q; tiques)
            if (q != ultimo) {
                tr.chaves ~= Chave(q);
                ultimo = q;
            }
        ts ~= tr;
    }
    long[][] quadros;
    auto r = paraQuadros(ts, t, quadros);
    JSONValue j = ["chaves": JSONValue(r.chaves)];
    j["deslocadas"] = r.deslocadas;
    j["fundidas"] = r.fundidas;
    j["maior_deslocamento_quadros"] = cast(double) r.maiorDeslocamento / t.tiquesPorQuadro;
    return j;
}

int main(string[] args) {
    if (args.length != 2) return 2;
    JSONValue saida = ["tempo": tempo()];
    saida["desenho"] = desenho();
    saida["interacao"] = interacao();
    saida["exportacao"] = exportacao();
    write(args[1], saida.toPrettyString);
    foreach (c; saida["interacao"].array)
        if (!c["ok"].boolean) return 1;
    return 0;
}
