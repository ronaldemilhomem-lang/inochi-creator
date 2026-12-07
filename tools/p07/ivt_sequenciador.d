/**
P07: protótipo do sequenciador (linha do tempo), sem dependência de interface.

O mesmo arquivo roda nos testes do D (tools/p07) e dentro do build de automação do editor, que
desenha as primitivas com o ImGui (`Pincel`). A entrada de cada quadro chega pronta
(`EntradaQuadro`), do ImGui ou de um roteiro de teste.

Tempo (AN01): tiques inteiros de 1/705.600.000 s (o "flick"), que dividem exatamente os quadros
de 24, 25, 30, 48, 50, 60, 72, 90, 100, 120, 144 e 240 FPS e os NTSC (24000/1001, 30000/1001,
60000/1001). O FPS de uma animação é uma razão (`Taxa`), não um float; a edição não fica presa a
um quadro, e a exportação para o formato original arredonda ao quadro e conta o que mudou.

Interação (P07): clique seleciona; Shift soma; Ctrl alterna; arrastar no vazio seleciona por
caixa entre trilhas; arrastar uma chave selecionada move todas as selecionadas, presas ao
quadro (Alt solta do quadro), recusando o passo que colidiria com outra chave ou sairia da
animação; Ctrl+roda dá zoom ancorado no cursor; Shift+roda rola na horizontal; Delete apaga a
seleção. Nada depende do tempo entre quadros.

Desenho: só o que está visível. A grade escolhe o passo (1, 2, 5, 10, 20, 50... quadros) para
ter no mínimo 8 px entre linhas, uma linha para todas as trilhas; as chaves visíveis saem de
uma busca binária, e chaves no mesmo pixel viram um losango só.

SPDX-License-Identifier: BSD-2-Clause
*/
module ivt_sequenciador;

import std.algorithm : max, min, sort, swap;
import std.math : abs, ceil, floor, pow, round;

enum long TIQUES_POR_SEGUNDO = 705_600_000;

/// Quadros por segundo como razão (`num / den`).
struct Taxa {
    long num = 60, den = 1;

    double fps() const { return cast(double) num / den; }

    /// O quadro cai num número inteiro de tiques.
    bool exata() const { return (TIQUES_POR_SEGUNDO * den) % num == 0; }

    /// Tiques por quadro (arredondado quando `exata` é falso).
    long tiquesPorQuadro() const {
        return exata ? TIQUES_POR_SEGUNDO * den / num : cast(long) round(cast(double) TIQUES_POR_SEGUNDO * den / num);
    }
}

immutable Taxa[] TAXAS_CONHECIDAS = [
    Taxa(12, 1), Taxa(15, 1), Taxa(24000, 1001), Taxa(24, 1), Taxa(25, 1), Taxa(30000, 1001), Taxa(30, 1),
    Taxa(48, 1), Taxa(50, 1), Taxa(60000, 1001), Taxa(60, 1), Taxa(72, 1), Taxa(90, 1), Taxa(100, 1),
    Taxa(120, 1), Taxa(144, 1), Taxa(240, 1),
];

long mdc(long a, long b) {
    while (b) {
        immutable t = a % b;
        a = b;
        b = t;
    }
    return a;
}

/// A taxa de uma animação original a partir do `timestep` em float. Reconhece as conhecidas
/// (inclusive 23,976 digitado na janela, que vira 24000/1001); outras viram milésimos de FPS.
Taxa taxaDoTimestep(float timestep) {
    foreach (t; TAXAS_CONHECIDAS) {
        immutable double ts = 1.0 / t.fps;
        if (abs(timestep - ts) <= 2e-6 * ts)
            return t;
    }
    long num = cast(long) round(1000.0 / timestep), den = 1000;
    immutable g = mdc(num, den);
    return Taxa(num / g, den / g);
}

long quadroParaTique(long quadro, Taxa t) { return quadro * t.tiquesPorQuadro; }

double tiqueParaQuadro(long tique, Taxa t) { return cast(double) tique / t.tiquesPorQuadro; }

long quadroMaisProximo(long tique, Taxa t) { return cast(long) round(tiqueParaQuadro(tique, t)); }

struct Chave {
    long tique;
    float valor = 0;
    float tensao = 0.5;
    bool selecionada;
}

struct Trilha {
    string nome;
    Chave[] chaves; /// em ordem de tique, sem dois no mesmo tique
}

/// Entrada de um quadro, em coordenadas do widget (0, 0 no canto de cima à esquerda das trilhas).
struct EntradaQuadro {
    float mx = -1, my = -1;
    bool botao;          /// botão esquerdo apertado neste quadro
    float roda = 0;      /// entalhes da roda (positivo para cima)
    bool ctrl, shift, alt;
    bool apagar;         /// tecla Delete apertada neste quadro
}

/// Destino das primitivas; o editor liga ao ImDrawList, os testes só contam.
interface Pincel {
    void linha(float x0, float y0, float x1, float y1, uint cor);
    void losango(float cx, float cy, float raio, uint cor, bool selecionado);
    void retangulo(float x0, float y0, float x1, float y1, uint cor, bool cheio);
}

struct Contagem {
    long linhas, losangos, retangulos;
}

final class Contador : Pincel {
    Contagem c;
    void linha(float, float, float, float, uint) { ++c.linhas; }
    void losango(float, float, float, uint, bool) { ++c.losangos; }
    void retangulo(float, float, float, float, uint, bool) { ++c.retangulos; }
}

enum Arraste { nenhum, pendente, mover, caixa }

enum uint COR_GRADE = 0x40FFFFFF, COR_TRILHA_PAR = 0x14FFFFFF, COR_TRILHA_IMPAR = 0x0AFFFFFF,
          COR_CHAVE = 0xFF3080FF, COR_SELECAO = 0xFF30D0FF, COR_CAIXA = 0x6030D0FF;

final class Sequenciador {
    Trilha[] trilhas;
    Taxa taxa;
    long duracao;            /// tiques
    double inicio = 0;       /// tique na borda esquerda
    double tpp;              /// tiques por pixel (zoom)
    float alturaTrilha = 26;
    float topo = 0;          /// rolagem vertical, px
    float raioChave = 6;
    float folgaClique = 3;   /// px antes de um clique virar arraste

    // estado da interação
    Arraste arraste;
    float sx, sy;            /// onde o botão desceu
    bool botaoAntes;
    long deltaValido;        /// tiques aplicados ao mover
    long[][] originais;      /// tique de cada chave no começo do mover (por trilha; -1 se não selecionada)
    float cx0, cy0, cx1, cy1;
    bool caixaSoma;
    Contagem ultimo;

    this(Trilha[] trilhas, Taxa taxa, long duracao) {
        this.trilhas = trilhas;
        this.taxa = taxa;
        this.duracao = duracao;
        tpp = taxa.tiquesPorQuadro / 16.0; // 16 px por quadro, como o FRAME_WIDTH do original
    }

    float xDe(long tique) const { return cast(float)((tique - inicio) / tpp); }
    double tiqueDe(float x) const { return inicio + x * tpp; }

    size_t selecionadas() const {
        size_t n;
        foreach (ref t; trilhas)
            foreach (ref k; t.chaves)
                n += k.selecionada;
        return n;
    }

    void limparSelecao() {
        foreach (ref t; trilhas)
            foreach (ref k; t.chaves)
                k.selecionada = false;
    }

    /// Primeira chave com tique >= `tique`.
    static size_t limiteInferior(const Chave[] ks, double tique) {
        size_t lo = 0, hi = ks.length;
        while (lo < hi) {
            immutable m = (lo + hi) / 2;
            if (ks[m].tique < tique) lo = m + 1;
            else hi = m;
        }
        return lo;
    }

    /// Chave sob o ponto (trilha, índice) ou (-1, -1).
    void chaveEm(float x, float y, out ptrdiff_t ti, out ptrdiff_t ki) const {
        ti = ki = -1;
        immutable t = cast(ptrdiff_t) floor((y + topo) / alturaTrilha);
        if (t < 0 || t >= cast(ptrdiff_t) trilhas.length) return;
        const ks = trilhas[t].chaves;
        immutable i = limiteInferior(ks, tiqueDe(x - raioChave));
        float melhor = raioChave + 1;
        foreach (j; i .. ks.length) {
            immutable d = abs(xDe(ks[j].tique) - x);
            if (xDe(ks[j].tique) > x + raioChave) break;
            if (d <= raioChave && d < melhor) {
                melhor = d;
                ti = t;
                ki = cast(ptrdiff_t) j;
            }
        }
    }

    /// Zoom por entalhes, ancorado em x (o tique sob o cursor não muda).
    void zoom(float entalhes, float x, float largura) {
        immutable double t = tiqueDe(x);
        immutable double minimo = taxa.tiquesPorQuadro / 64.0;             // 64 px por quadro
        immutable double maximo = max(duracao, taxa.tiquesPorQuadro) / (0.1 * max(largura, 1.0f)); // tudo em 10% da largura
        tpp = min(max(tpp * pow(1.25, -entalhes), minimo), maximo);
        inicio = t - x * tpp;
    }

    /// Aplica `delta` às chaves selecionadas a partir de `originais`, se for válido.
    bool tentarMover(long delta) {
        foreach (ti, ref t; trilhas) {
            long[] novos;
            foreach (ki, ref k; t.chaves) {
                immutable o = originais[ti][ki];
                if (o < 0) continue;
                immutable n = o + delta;
                if (n < 0 || n > duracao) return false;
                novos ~= n;
            }
            if (!novos.length) continue;
            // colisão com chave não selecionada da mesma trilha
            foreach (ki, ref k; t.chaves) {
                if (originais[ti][ki] >= 0) continue;
                foreach (n; novos)
                    if (n == k.tique) return false;
            }
        }
        foreach (ti, ref t; trilhas)
            foreach (ki, ref k; t.chaves)
                if (originais[ti][ki] >= 0)
                    k.tique = originais[ti][ki] + delta;
        deltaValido = delta;
        return true;
    }

    void ordenar() {
        foreach (ref t; trilhas)
            sort!((a, b) => a.tique < b.tique)(t.chaves);
    }

    /// Processa a entrada e desenha um quadro.
    void quadro(EntradaQuadro e, float largura, float altura, Pincel p) {
        // roda
        if (e.roda != 0 && e.mx >= 0 && e.mx <= largura && e.my >= 0 && e.my <= altura) {
            if (e.ctrl) zoom(e.roda, e.mx, largura);
            else if (e.shift) inicio -= e.roda * 64 * tpp;
            else topo = max(0.0f, min(topo - e.roda * alturaTrilha, max(0.0f, trilhas.length * alturaTrilha - altura)));
        }
        if (e.apagar) {
            foreach (ref t; trilhas) {
                Chave[] fica;
                foreach (k; t.chaves)
                    if (!k.selecionada) fica ~= k;
                t.chaves = fica;
            }
        }
        // botão
        immutable desceu = e.botao && !botaoAntes, subiu = !e.botao && botaoAntes;
        if (desceu && e.mx >= 0 && e.mx <= largura && e.my >= 0 && e.my <= altura) {
            sx = e.mx;
            sy = e.my;
            ptrdiff_t ti, ki;
            chaveEm(e.mx, e.my, ti, ki);
            if (ti >= 0) {
                auto k = &trilhas[ti].chaves[ki];
                if (e.ctrl) k.selecionada = !k.selecionada;
                else if (e.shift) k.selecionada = true;
                else if (!k.selecionada) {
                    limparSelecao();
                    k.selecionada = true;
                }
                arraste = k.selecionada ? Arraste.pendente : Arraste.nenhum;
            } else {
                caixaSoma = e.shift || e.ctrl;
                if (!caixaSoma) limparSelecao();
                arraste = Arraste.caixa;
                cx0 = cx1 = e.mx;
                cy0 = cy1 = e.my;
            }
        }
        if (e.botao && arraste == Arraste.pendente && abs(e.mx - sx) > folgaClique) {
            arraste = Arraste.mover;
            originais = new long[][trilhas.length];
            foreach (ti, ref t; trilhas) {
                originais[ti] = new long[t.chaves.length];
                foreach (ki, ref k; t.chaves)
                    originais[ti][ki] = k.selecionada ? k.tique : -1;
            }
            deltaValido = 0;
        }
        if (e.botao && arraste == Arraste.mover) {
            immutable double bruto = (e.mx - sx) * tpp;
            immutable long tpq = taxa.tiquesPorQuadro;
            immutable long delta = e.alt ? cast(long) round(bruto) : cast(long) round(bruto / tpq) * tpq;
            if (delta != deltaValido) tentarMover(delta);
        }
        if (e.botao && arraste == Arraste.caixa) {
            cx1 = e.mx;
            cy1 = e.my;
        }
        if (subiu) {
            if (arraste == Arraste.mover) ordenar();
            if (arraste == Arraste.caixa) {
                immutable x0 = min(cx0, cx1), x1 = max(cx0, cx1), y0 = min(cy0, cy1), y1 = max(cy0, cy1);
                foreach (ti, ref t; trilhas) {
                    immutable float yc = ti * alturaTrilha - topo + alturaTrilha / 2;
                    if (yc < y0 || yc > y1) continue;
                    foreach (ref k; t.chaves) {
                        immutable x = xDe(k.tique);
                        if (x >= x0 && x <= x1) k.selecionada = true;
                    }
                }
            }
            arraste = Arraste.nenhum;
        }
        botaoAntes = e.botao;
        desenhar(largura, altura, p);
    }

    /// Passo da grade em quadros: 1, 2, 5, 10, 20, 50... com no mínimo 8 px entre linhas.
    long passoGrade() const {
        immutable double pxPorQuadro = taxa.tiquesPorQuadro / tpp;
        long passo = 1;
        immutable long[3] fatores = [1, 2, 5];
        for (long dez = 1; ; dez *= 10)
            foreach (f; fatores) {
                passo = f * dez;
                if (passo * pxPorQuadro >= 8) return passo;
            }
    }

    void desenhar(float largura, float altura, Pincel p) {
        auto antes = new Contador;
        Pincel[2] alvo = [p, antes];
        void linha(float a, float b, float c, float d, uint cor) { foreach (q; alvo) if (q) q.linha(a, b, c, d, cor); }
        void losango(float a, float b, float r, uint cor, bool s) { foreach (q; alvo) if (q) q.losango(a, b, r, cor, s); }
        void retangulo(float a, float b, float c, float d, uint cor, bool ch) { foreach (q; alvo) if (q) q.retangulo(a, b, c, d, cor, ch); }

        immutable size_t t0 = cast(size_t) max(0.0f, floor(topo / alturaTrilha));
        immutable size_t t1 = min(trilhas.length, cast(size_t) ceil((topo + altura) / alturaTrilha));
        immutable float xFim = min(largura, xDe(duracao));
        // fundo das trilhas visíveis
        foreach (ti; t0 .. t1) {
            immutable float y = ti * alturaTrilha - topo;
            retangulo(max(0.0f, xDe(0)), y, xFim, y + alturaTrilha, ti % 2 ? COR_TRILHA_IMPAR : COR_TRILHA_PAR, true);
        }
        // grade: uma linha por passo visível, da primeira à última trilha visível
        immutable long passo = passoGrade();
        immutable double q0 = max(0.0, tiqueParaQuadro(cast(long) floor(inicio), taxa));
        immutable float yFim = min(altura, (t1 > t0 ? t1 * alturaTrilha - topo : 0));
        for (long q = cast(long) ceil(q0 / passo) * passo; ; q += passo) {
            immutable float x = xDe(quadroParaTique(q, taxa));
            if (x > xFim) break;
            if (x >= 0) linha(x, 0, x, yFim, COR_GRADE);
        }
        // chaves visíveis, uma por pixel
        foreach (ti; t0 .. t1) {
            immutable float y = ti * alturaTrilha - topo + alturaTrilha / 2;
            const ks = trilhas[ti].chaves;
            size_t i = limiteInferior(ks, tiqueDe(-raioChave));
            float xUltimo = -1e30;
            bool selGrupo;
            float xGrupo;
            bool temGrupo;
            for (; i < ks.length; ++i) {
                immutable float x = xDe(ks[i].tique);
                if (x > largura + raioChave) break;
                if (temGrupo && x - xGrupo < 1) {
                    selGrupo |= ks[i].selecionada;
                    continue;
                }
                if (temGrupo) losango(xGrupo, y, raioChave, selGrupo ? COR_SELECAO : COR_CHAVE, selGrupo);
                xGrupo = x;
                selGrupo = ks[i].selecionada;
                temGrupo = true;
            }
            if (temGrupo) losango(xGrupo, y, raioChave, selGrupo ? COR_SELECAO : COR_CHAVE, selGrupo);
        }
        if (arraste == Arraste.caixa)
            retangulo(min(cx0, cx1), min(cy0, cy1), max(cx0, cx1), max(cy0, cy1), COR_CAIXA, false);
        ultimo = antes.c;
    }
}

/// Resultado de levar chaves em tiques para quadros inteiros do formato original.
struct Exportacao {
    long chaves, deslocadas, fundidas;
    long maiorDeslocamento; /// tiques
}

/// Arredonda cada chave ao quadro mais próximo; duas chaves no mesmo quadro viram uma (fica a
/// última, como o editor original ao gravar um valor no quadro de uma chave existente).
Exportacao paraQuadros(const Trilha[] trilhas, Taxa t, out long[][] quadros) {
    Exportacao r;
    quadros = new long[][trilhas.length];
    foreach (ti, ref tr; trilhas) {
        foreach (k; tr.chaves) {
            ++r.chaves;
            immutable q = quadroMaisProximo(k.tique, t);
            immutable d = abs(quadroParaTique(q, t) - k.tique);
            if (d) {
                ++r.deslocadas;
                r.maiorDeslocamento = max(r.maiorDeslocamento, d);
            }
            if (quadros[ti].length && quadros[ti][$ - 1] == q) {
                ++r.fundidas;
                continue;
            }
            quadros[ti] ~= q;
        }
    }
    return r;
}

version (unittest) {
    Sequenciador exemplo() {
        auto t = Taxa(24, 1);
        Trilha[] ts;
        foreach (i; 0 .. 3) {
            Trilha tr;
            tr.nome = "t";
            foreach (q; [0L, 10, 20, 30])
                tr.chaves ~= Chave(quadroParaTique(q, t), q);
            ts ~= tr;
        }
        return new Sequenciador(ts, t, quadroParaTique(100, t));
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
}

unittest {
    // tiques: quadros exatos nas taxas comuns e nas NTSC
    foreach (t; TAXAS_CONHECIDAS)
        assert(t.exata, "taxa sem tique exato");
    assert(Taxa(24000, 1001).tiquesPorQuadro == 29_429_400);
    assert(quadroParaTique(24, Taxa(24, 1)) == TIQUES_POR_SEGUNDO);
    assert(tiqueParaQuadro(quadroParaTique(123_456, Taxa(30000, 1001)), Taxa(30000, 1001)) == 123_456);
    // timestep em float do editor -> taxa
    assert(taxaDoTimestep(1.0 / 24.0f) == Taxa(24, 1));
    assert(taxaDoTimestep(1.0 / 23.976f) == Taxa(24000, 1001));
    assert(taxaDoTimestep(1.0 / 60.0f) == Taxa(60, 1));
    assert(taxaDoTimestep(1.0 / 37.0f) == Taxa(37, 1));
}

unittest {
    // clique, Shift, Ctrl
    auto s = exemplo();
    auto c = new Contador;
    immutable float y0 = 13, y1 = 39;
    s.quadro(em(s.xDe(s.trilhas[0].chaves[1].tique), y0, true), 800, 200, c);
    s.quadro(em(s.xDe(s.trilhas[0].chaves[1].tique), y0, false), 800, 200, c);
    assert(s.selecionadas == 1 && s.trilhas[0].chaves[1].selecionada);
    s.quadro(em(s.xDe(s.trilhas[1].chaves[2].tique), y1, true, true), 800, 200, c);
    s.quadro(em(s.xDe(s.trilhas[1].chaves[2].tique), y1, false, true), 800, 200, c);
    assert(s.selecionadas == 2);
    s.quadro(em(s.xDe(s.trilhas[1].chaves[2].tique), y1, true, false, true), 800, 200, c);
    s.quadro(em(s.xDe(s.trilhas[1].chaves[2].tique), y1, false, false, true), 800, 200, c);
    assert(s.selecionadas == 1);
    // clique no vazio limpa
    s.quadro(em(790, y0, true), 800, 200, c);
    s.quadro(em(790, y0, false), 800, 200, c);
    assert(s.selecionadas == 0);
}

unittest {
    // caixa entre as trilhas 0 e 1, cobrindo os quadros 10 e 20
    auto s = exemplo();
    auto c = new Contador;
    immutable xa = s.xDe(quadroParaTique(5, s.taxa)), xb = s.xDe(quadroParaTique(25, s.taxa));
    s.quadro(em(xa, 2, true), 800, 200, c);
    s.quadro(em(xb, 45, true), 800, 200, c);
    assert(c.c.retangulos > 0);
    s.quadro(em(xb, 45, false), 800, 200, c);
    assert(s.selecionadas == 4);
    foreach (ti; 0 .. 2)
        assert(s.trilhas[ti].chaves[1].selecionada && s.trilhas[ti].chaves[2].selecionada);
}

unittest {
    // mover várias chaves juntas, presas ao quadro; colisão recusada; Alt solta do quadro
    auto s = exemplo();
    auto c = new Contador;
    foreach (ti; 0 .. 2)
        s.trilhas[ti].chaves[1].selecionada = true;  // quadro 10 nas trilhas 0 e 1
    immutable float x = s.xDe(s.trilhas[0].chaves[1].tique);
    immutable float pq = cast(float)(s.taxa.tiquesPorQuadro / s.tpp);
    s.quadro(em(x, 13, true), 800, 200, c);
    s.quadro(em(x + 3.4f * pq, 13, true), 800, 200, c);  // 3,4 quadros -> 3
    s.quadro(em(x + 3.4f * pq, 13, false), 800, 200, c);
    foreach (ti; 0 .. 2)
        assert(s.trilhas[ti].chaves[1].tique == quadroParaTique(13, s.taxa));
    assert(s.trilhas[2].chaves[1].tique == quadroParaTique(10, s.taxa));
    // levar para o quadro 20 colide com a chave existente: fica no último passo válido
    immutable float x2 = s.xDe(s.trilhas[0].chaves[1].tique);
    s.quadro(em(x2, 13, true), 800, 200, c);
    s.quadro(em(x2 + 6 * pq, 13, true), 800, 200, c);   // 19: vale
    s.quadro(em(x2 + 7 * pq, 13, true), 800, 200, c);   // 20: colide
    s.quadro(em(x2 + 7 * pq, 13, false), 800, 200, c);
    assert(s.trilhas[0].chaves[1].tique == quadroParaTique(19, s.taxa));
    // Alt: meio quadro
    immutable float x3 = s.xDe(s.trilhas[0].chaves[1].tique);
    s.quadro(em(x3, 13, true), 800, 200, c);
    s.quadro(em(x3 - 0.5f * pq, 13, true, false, false, true), 800, 200, c);
    s.quadro(em(x3 - 0.5f * pq, 13, false, false, false, true), 800, 200, c);
    assert(abs(tiqueParaQuadro(s.trilhas[0].chaves[1].tique, s.taxa) - 18.5) < 1e-3);
    // Delete apaga as selecionadas
    EntradaQuadro del;
    del.apagar = true;
    s.quadro(del, 800, 200, c);
    assert(s.trilhas[0].chaves.length == 3 && s.trilhas[1].chaves.length == 3 && s.trilhas[2].chaves.length == 4);
}

unittest {
    // zoom ancorado: o tique sob o cursor não muda; independe do tempo entre quadros
    auto s = exemplo();
    auto c = new Contador;
    immutable double antes = s.tiqueDe(300);
    EntradaQuadro e = em(300, 10, false, false, true);
    e.roda = 3;
    s.quadro(e, 800, 200, c);
    assert(abs(s.tiqueDe(300) - antes) < 1e-3 * s.tpp);
    assert(abs(s.tpp - s.taxa.tiquesPorQuadro / 16.0 * pow(1.25, -3)) < 1e-6 * s.tpp);
}

unittest {
    // desenho limitado ao visível: 32 trilhas de 36000 quadros, 1200 x 200 px
    auto t = Taxa(60, 1);
    Trilha[] ts;
    foreach (i; 0 .. 32) {
        Trilha tr;
        foreach (q; 0 .. 600)
            tr.chaves ~= Chave(quadroParaTique(q * 60, t), 0);
        ts ~= tr;
    }
    auto s = new Sequenciador(ts, t, quadroParaTique(36_000, t));
    auto c = new Contador;
    s.quadro(EntradaQuadro.init, 1200, 200, c);
    assert(c.c.linhas <= 1200 / 8 + 2 && c.c.retangulos <= 9);
    // tudo visível (zoom mínimo): ainda no máximo uma chave por pixel em cada trilha visível
    s.tpp = quadroParaTique(36_000, t) / 1200.0;
    s.inicio = 0;
    c = new Contador;
    s.quadro(EntradaQuadro.init, 1200, 200, c);
    assert(c.c.losangos <= 9 * 1201 && c.c.linhas <= 1200 / 8 + 2);
}

unittest {
    // exportar para quadros: chaves fora do quadro arredondam e duas no mesmo quadro se fundem
    auto t = Taxa(24, 1);
    Trilha tr;
    immutable tpq = t.tiquesPorQuadro;
    tr.chaves = [Chave(0), Chave(10 * tpq - tpq / 4), Chave(10 * tpq + tpq / 3), Chave(20 * tpq)];
    long[][] q;
    auto r = paraQuadros([tr], t, q);
    assert(r.chaves == 4 && r.deslocadas == 2 && r.fundidas == 1);
    assert(q[0] == [0L, 10, 20]);
    assert(r.maiorDeslocamento == tpq / 3);
}
