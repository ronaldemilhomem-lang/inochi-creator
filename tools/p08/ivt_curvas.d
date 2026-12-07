/**
P08: protótipo de curvas de animação — interpolação, alças, conversão do formato original e
editor gráfico (sem dependência de interface).

Três partes:
- Réplica da interpolação original (`avaliarLegado`): `AnimationLane.get` do Inochi2D fixado no
  BASE.lock (Nearest, Linear, Stepped, Cubic e Bezier com `tension`), em `float` como lá, para
  abrir animações antigas sem mudar nada. Conferida contra o SDK pela ação
  `curvas_original` do build de automação.
- Curva nova (`Curva`): tempo em tiques (P07); cada chave tem a interpolação do trecho que começa
  nela (constante, linear ou Bézier) e alças de entrada e saída em (tiques, valor), com modo
  automático, automático limitado (sem passar das chaves vizinhas), alinhado (mesma inclinação dos
  dois lados) ou livre. O Bézier é resolvido no tempo (x(u) = t por Newton com bissecção).
  `doLegado` converte uma trilha original: exata para Linear, Stepped, Cubic e Nearest, e para
  Bezier enquanto a tensão não satura.
- Editor gráfico (`EditorCurvas`): tempo na horizontal e valor na vertical; clique, Shift, Ctrl e
  caixa selecionam chaves; arrastar move as selecionadas (tempo preso ao quadro, Alt solta) ou uma
  alça; zoom no valor com a roda, no tempo com Ctrl+roda, ancorados no cursor; desfazer e refazer
  por fotografia das curvas. Desenha só o visível, com o Bézier em segmentos de até 4 px.

SPDX-License-Identifier: BSD-2-Clause
*/
module ivt_curvas;

import core.bitop : bsf;
import std.algorithm : clamp, max, min, sort;
import std.math : abs, ceil, floor, isFinite, log10, pow, round;
import ivt_sequenciador : Taxa, Pincel, Contador, Contagem, EntradaQuadro, quadroParaTique, tiqueParaQuadro, quadroMaisProximo;

// --------------------------------------------------------------------------------------------
// Original (réplica do Inochi2D 0.8.7)

enum ModoLegado { Nearest, Linear, Stepped, Cubic, Bezier } // mesma ordem do InterpolateMode

struct ChaveLegada {
    int quadro;
    float valor;
    float tensao = 0.5f;
}

float legadoLerp(float a, float b, float t) { return a * (1 - t) + b * t; }

float legadoCubic(float p0, float p1, float p2, float p3, float t) {
    float a = -0.5 * p0 + 1.5 * p1 - 1.5 * p2 + 0.5 * p3;
    float b = p0 - 2.5 * p1 + 2 * p2 - 0.5 * p3;
    float c = -0.5 * p0 + 0.5 * p2;
    float d = p1;
    return a * (t ^^ 3) + b * (t ^^ 2) + c * t + d;
}

float legadoHermite(float x, float tx, float y, float ty, float t) {
    float h1 = 2 * t ^^ 3 - 3 * t ^^ 2 + 1;
    float h2 = -2 * t ^^ 3 + 3 * t ^^ 2;
    float h3 = t ^^ 3 - 2 * t ^^ 2 + t;
    float h4 = t ^^ 3 - t ^^ 2;
    return h1 * x + h3 * tx + h2 * y + h4 * ty;
}

/// `AnimationLane.get(frame, snap)`; `snap` é o "travar no FPS" do player (`floor` do quadro).
float avaliarLegado(const ChaveLegada[] frames, ModoLegado modo, float frame, bool snap = false) {
    if (frames.length == 0) return 0;
    if (snap) frame = floor(frame);
    if (frames.length == 1) return frames[0].valor;
    foreach (i; 0 .. frames.length) {
        if (frames[i].quadro < frame) continue;
        if (i == 0) return frames[0].valor;
        float tonext = cast(float) frames[i].quadro - frame;
        float ilen = (cast(float) frames[i].quadro - cast(float) frames[i - 1].quadro);
        float t = 1 - (tonext / ilen);
        float tension = frames[i].tensao;
        final switch (modo) {
            case ModoLegado.Nearest: return t > 0.5 ? frames[i].valor : frames[i - 1].valor;
            case ModoLegado.Stepped: return frames[i - 1].valor;
            case ModoLegado.Linear: return legadoLerp(frames[i - 1].valor, frames[i].valor, t);
            case ModoLegado.Cubic:
                float prev = frames[max(cast(ptrdiff_t) i - 2, 0)].valor;
                float curr = frames[max(cast(ptrdiff_t) i - 1, 0)].valor;
                float next1 = frames[min(cast(ptrdiff_t) i, frames.length - 1)].valor;
                float next2 = frames[min(cast(ptrdiff_t) i + 1, frames.length - 1)].valor;
                return legadoCubic(prev, curr, next1, next2, t);
            case ModoLegado.Bezier:
                return legadoLerp(frames[i - 1].valor, frames[i].valor,
                                  clamp(legadoHermite(0, 2 * tension, 1, 2 * tension, t), 0.0f, 1.0f));
        }
    }
    return frames[$ - 1].valor;
}

// --------------------------------------------------------------------------------------------
// Curva nova

enum Interp : ubyte { constante, linear, bezier }
enum ModoAlca : ubyte { automatico, limitado, alinhado, livre }

struct Alca {
    double dt = 0, dv = 0; /// relativa à chave; entrada com dt <= 0, saída com dt >= 0
}

struct ChaveCurva {
    long tique;
    double valor;
    Interp interp = Interp.bezier; /// do trecho que começa nesta chave
    ModoAlca modo = ModoAlca.limitado;
    Alca entrada, saida;
    bool sel, selEntrada, selSaida;
}

struct Curva {
    string nome;
    ChaveCurva[] chaves; /// em ordem de tique, sem repetição
    /// Semântica do original: no instante exato de uma chave vale o trecho que termina nela (o
    /// Stepped só troca depois da chave). Ligada por `doLegado`; a curva nova usa a convenção
    /// comum (a chave vale a partir do seu instante).
    bool aEsquerda;

    Curva dup() const {
        Curva c;
        c.nome = nome;
        c.chaves = chaves.dup;
        c.aEsquerda = aEsquerda;
        return c;
    }
}

/// Recalcula as alças das chaves em modo automático ou limitado.
///
/// Automático: inclinação de Bessel (parábola pelas três chaves, ponderada pelos intervalos).
/// Limitado: a mesma, zerada nos extremos locais e limitada a 3 vezes cada secante (Fritsch e
/// Carlson), o que impede a curva de passar das chaves vizinhas. Nas pontas, a secante do único
/// trecho (limitado: zero). As alças ficam a 1/3 do intervalo, como um Hermite cúbico.
void recalcularAuto(ref Curva c) {
    auto k = c.chaves;
    immutable n = k.length;
    foreach (i; 0 .. n) {
        if (k[i].modo != ModoAlca.automatico && k[i].modo != ModoAlca.limitado) continue;
        immutable bool lim = k[i].modo == ModoAlca.limitado;
        double h0 = i > 0 ? k[i].tique - k[i - 1].tique : 0, h1 = i + 1 < n ? k[i + 1].tique - k[i].tique : 0;
        double d0 = i > 0 ? (k[i].valor - k[i - 1].valor) / h0 : 0, d1 = i + 1 < n ? (k[i + 1].valor - k[i].valor) / h1 : 0;
        double m;
        if (i == 0 || i + 1 == n) m = lim ? 0 : (i == 0 ? d1 : d0);
        else {
            m = (d0 * h1 + d1 * h0) / (h0 + h1);
            if (lim) {
                if (d0 * d1 <= 0) m = 0;
                else {
                    immutable double teto = 3 * min(abs(d0), abs(d1));
                    if (abs(m) > teto) m = m > 0 ? teto : -teto;
                }
            }
        }
        if (n == 1) m = 0;
        k[i].entrada = Alca(-h0 / 3, -m * h0 / 3);
        k[i].saida = Alca(h1 / 3, m * h1 / 3);
    }
}

/// Bézier cúbico em (tempo, valor) entre as chaves i e i+1, com as alças presas ao intervalo.
/// O tempo fica relativo à primeira chave (`base`), para não perder precisão com tiques grandes.
struct Segmento {
    double base, x1, x2, x3, y0, y1, y2, y3; // x0 = 0
    int iteracoes; /// do último `resolver`

    static Segmento de(const ChaveCurva a, const ChaveCurva b) {
        immutable double h = b.tique - a.tique;
        immutable double sdt = clamp(a.saida.dt, 0.0, h), edt = clamp(-b.entrada.dt, 0.0, h);
        // mantém a inclinação da alça ao encurtá-la
        immutable double sdv = a.saida.dt > 0 ? a.saida.dv * sdt / a.saida.dt : 0;
        immutable double edv = b.entrada.dt < 0 ? b.entrada.dv * edt / -b.entrada.dt : 0;
        return Segmento(a.tique, sdt, h - edt, h, a.valor, a.valor + sdv, b.valor + edv, b.valor);
    }

    double xRel(double u) const {
        immutable double v = 1 - u;
        return 3 * v * v * u * x1 + 3 * v * u * u * x2 + u * u * u * x3;
    }

    double y(double u) const {
        immutable double v = 1 - u;
        return v * v * v * y0 + 3 * v * v * u * y1 + 3 * v * u * u * y2 + u * u * u * y3;
    }

    void em(double u, out double x, out double yy) const {
        x = base + xRel(u);
        yy = y(u);
    }

    /// u com x(u) = t: Newton a partir da proporção, com bissecção quando sai do intervalo.
    /// Para em 1e-9 do intervalo (abaixo de um tique em qualquer trecho de até 10^9 tiques).
    double resolver(double t) {
        immutable double alvo = t - base, tol = x3 * 1e-12 + 1e-9;
        double lo = 0, hi = 1, u = clamp(alvo / x3, 0.0, 1.0);
        foreach (it; 0 .. 100) {
            iteracoes = it + 1;
            immutable double f = xRel(u) - alvo;
            if (abs(f) <= tol) return u;
            if (f > 0) hi = u;
            else lo = u;
            immutable double v = 1 - u;
            immutable double dx = 3 * v * v * x1 + 6 * v * u * (x2 - x1) + 3 * u * u * (x3 - x2);
            double nu = dx != 0 ? u - f / dx : (lo + hi) / 2;
            if (!(nu > lo && nu < hi)) nu = (lo + hi) / 2;
            if (hi - lo < 1e-15) return u;
            u = nu;
        }
        return u;
    }
}

/// Índice da última chave com tique <= t (ou < t com `estrito`), ou -1.
ptrdiff_t trechoDe(const ChaveCurva[] k, double t, bool estrito = false) {
    size_t lo = 0, hi = k.length;
    while (lo < hi) {
        immutable m = (lo + hi) / 2;
        if (k[m].tique < t || !estrito && k[m].tique == t) lo = m + 1;
        else hi = m;
    }
    return cast(ptrdiff_t) lo - 1;
}

double avaliar(const Curva c, double t) {
    const k = c.chaves;
    if (k.length == 0) return 0;
    if (t <= k[0].tique || k.length == 1) return k[0].valor;
    if (t > k[$ - 1].tique || !c.aEsquerda && t == k[$ - 1].tique) return k[$ - 1].valor;
    immutable i = trechoDe(k, t, c.aEsquerda);
    const a = k[i], b = k[i + 1];
    final switch (a.interp) {
        case Interp.constante: return a.valor;
        case Interp.linear: return a.valor + (b.valor - a.valor) * (t - a.tique) / (b.tique - a.tique);
        case Interp.bezier:
            auto s = Segmento.de(a, b);
            return s.y(s.resolver(t));
    }
}

/// Converte uma trilha original para a curva nova.
///
/// Exata (a menos do arredondamento em `float` do original) em todos os modos: Linear, Stepped,
/// Nearest (uma chave a mais no meio de cada trecho), Cubic (Catmull-Rom uniforme do original:
/// alças a 1/3 com a tangente (p2 - p0)/2 de cada trecho) e Bezier (Hermite da tensão; com tensão
/// acima de 4,5, até 4 chaves a mais por trecho onde o original prende o valor). A curva sai com
/// `aEsquerda`, que reproduz o valor do original no instante exato das chaves.
Curva doLegado(const ChaveLegada[] fr, ModoLegado modo, Taxa taxa) {
    Curva c;
    c.aEsquerda = true;
    immutable n = fr.length;
    if (n == 0) return c;
    foreach (i, k; fr) {
        ChaveCurva ch;
        ch.tique = quadroParaTique(k.quadro, taxa);
        ch.valor = k.valor;
        ch.modo = ModoAlca.livre;
        final switch (modo) {
            case ModoLegado.Linear: ch.interp = Interp.linear; break;
            case ModoLegado.Stepped: ch.interp = Interp.constante; break;
            case ModoLegado.Nearest: ch.interp = Interp.constante; break;
            case ModoLegado.Cubic, ModoLegado.Bezier: ch.interp = Interp.bezier; break;
        }
        c.chaves ~= ch;
        // Nearest: troca no meio do trecho
        if (modo == ModoLegado.Nearest && i + 1 < n) {
            ChaveCurva meio;
            meio.tique = (quadroParaTique(k.quadro, taxa) + quadroParaTique(fr[i + 1].quadro, taxa)) / 2;
            meio.valor = fr[i + 1].valor;
            meio.interp = Interp.constante;
            meio.modo = ModoAlca.livre;
            if (meio.tique > ch.tique) c.chaves ~= meio;
        }
    }
    if (modo == ModoLegado.Cubic) {
        // Catmull-Rom uniforme no parâmetro do trecho: tangente (p2 - p0) / 2 por trecho, alça a 1/3
        foreach (i; 0 .. n - 1) {
            immutable double h = c.chaves[i + 1].tique - c.chaves[i].tique;
            immutable double p0 = fr[max(cast(ptrdiff_t) i - 1, 0)].valor, p1 = fr[i].valor, p2 = fr[i + 1].valor,
                             p3 = fr[min(i + 2, n - 1)].valor;
            c.chaves[i].saida = Alca(h / 3, (p2 - p0) / 2 / 3);
            c.chaves[i + 1].entrada = Alca(-h / 3, -(p3 - p1) / 2 / 3);
        }
    }
    if (modo == ModoLegado.Bezier) {
        // lerp(a, b, clamp(h(t), 0, 1)), h = hermite(0, 2τ, 1, 2τ, t): Hermite com inclinação 2τ(b - a)
        // nas duas pontas, τ da chave do fim do trecho. Quando h sai de [0, 1] (τ > 4,5), o trecho é
        // cortado nos tiques onde h cruza 0 e 1: os pedaços presos viram retas no valor da ponta, e
        // os outros, pedaços do mesmo Hermite (valor e inclinação nas pontas do pedaço).
        ChaveCurva[] novas;
        Alca entradaPendente;
        foreach (i; 0 .. n - 1) {
            immutable double a = fr[i].valor, b = fr[i + 1].valor, tau = fr[i + 1].tensao;
            immutable long ta = c.chaves[i].tique, H = c.chaves[i + 1].tique - ta;
            double hh(double t) { return 2 * tau * (2 * t ^^ 3 - 3 * t ^^ 2 + t) + 3 * t ^^ 2 - 2 * t ^^ 3; }
            double dh(double t) { return 2 * tau * (6 * t ^^ 2 - 6 * t + 1) + 6 * t - 6 * t ^^ 2; }
            long[] ts = [ta];
            if (tensaoSatura(fr[i + 1].tensao)) {
                long[] cortes;
                enum N = 512;
                foreach (alvo; [0.0, 1.0])
                    foreach (j; 0 .. N) {
                        double lo = j / cast(double) N, hi = (j + 1) / cast(double) N;
                        if ((hh(lo) - alvo) * (hh(hi) - alvo) >= 0) continue;
                        foreach (_; 0 .. 60) {
                            immutable double m = (lo + hi) / 2;
                            if ((hh(lo) - alvo) * (hh(m) - alvo) <= 0) hi = m;
                            else lo = m;
                        }
                        immutable long tq = ta + cast(long) round((lo + hi) / 2 * H);
                        if (tq > ta && tq < ta + H) cortes ~= tq;
                    }
                sort(cortes);
                foreach (q; cortes)
                    if (q > ts[$ - 1]) ts ~= q;
            }
            ts ~= ta + H;
            foreach (j; 0 .. ts.length - 1) {
                immutable double tp = (ts[j] - ta) / cast(double) H, tq = (ts[j + 1] - ta) / cast(double) H;
                ChaveCurva k = c.chaves[i];
                if (j > 0) {
                    k.tique = ts[j];
                    k.valor = a + (b - a) * clamp(hh(tp), 0.0, 1.0);
                }
                k.entrada = entradaPendente;
                immutable double meio = hh((tp + tq) / 2);
                if (meio < 0 || meio > 1) {
                    k.interp = Interp.linear;
                    k.saida = Alca.init;
                    entradaPendente = Alca.init;
                } else {
                    k.interp = Interp.bezier;
                    immutable double dt = (ts[j + 1] - ts[j]) / 3.0, du = (tq - tp) / 3;
                    k.saida = Alca(dt, (b - a) * dh(tp) * du);
                    entradaPendente = Alca(-dt, -(b - a) * dh(tq) * du);
                }
                novas ~= k;
            }
        }
        ChaveCurva ultima = c.chaves[n - 1];
        ultima.entrada = entradaPendente;
        novas ~= ultima;
        c.chaves = novas;
    }
    return c;
}

/// A tensão faz o Bezier original passar de [0, 1] antes do clamp (e a conversão deixa de ser exata)?
bool tensaoSatura(float tensao) {
    foreach (j; 0 .. 1001) {
        immutable float t = j / 1000.0f;
        immutable h = legadoHermite(0, 2 * tensao, 1, 2 * tensao, t);
        if (h < -1e-6 || h > 1 + 1e-6) return true;
    }
    return false;
}

/// Mesmas chaves, interpolações e alças (sem olhar a seleção).
bool mesmosDados(const Curva[] a, const Curva[] b) {
    if (a.length != b.length) return false;
    foreach (i; 0 .. a.length) {
        if (a[i].chaves.length != b[i].chaves.length || a[i].aEsquerda != b[i].aEsquerda) return false;
        foreach (j; 0 .. a[i].chaves.length) {
            const x = a[i].chaves[j], y = b[i].chaves[j];
            if (x.tique != y.tique || x.valor != y.valor || x.interp != y.interp || x.modo != y.modo
                || x.entrada != y.entrada || x.saida != y.saida) return false;
        }
    }
    return true;
}

struct ExportacaoLegado {
    ModoLegado modo;
    ChaveLegada[] chaves;
    bool exata;    /// mesmo valor em qualquer instante (a menos do float)
    string perda;  /// o que muda, quando não é exata
}

/// Grava uma curva no formato original (uma interpolação por trilha, chaves em quadros inteiros).
/// Só Linear, ou só constante, com as chaves em quadros inteiros, passa direto; o resto vira uma
/// chave Linear por quadro: igual nos quadros, aproximada entre eles.
ExportacaoLegado paraLegado(const Curva c, Taxa taxa) {
    ExportacaoLegado r;
    const k = c.chaves;
    bool noQuadro = true, linear = true, constante = true;
    foreach (i, ch; k) {
        noQuadro &= quadroParaTique(quadroMaisProximo(ch.tique, taxa), taxa) == ch.tique;
        if (i + 1 < k.length) {
            linear &= ch.interp == Interp.linear;
            constante &= ch.interp == Interp.constante;
        }
    }
    if (k.length <= 1 || noQuadro && (linear || constante)) {
        r.modo = constante && k.length > 1 ? ModoLegado.Stepped : ModoLegado.Linear;
        foreach (ch; k) r.chaves ~= ChaveLegada(cast(int) quadroMaisProximo(ch.tique, taxa), cast(float) ch.valor);
        r.exata = r.modo != ModoLegado.Stepped || c.aEsquerda;
        if (!r.exata)
            r.perda = "no quadro exato de cada chave o Stepped original ainda vale a anterior "
                ~ "(com 'travar no FPS', a troca aparece um quadro depois)";
        return r;
    }
    r.modo = ModoLegado.Linear;
    immutable long q0 = cast(long) floor(tiqueParaQuadro(k[0].tique, taxa)), q1 = cast(long) ceil(tiqueParaQuadro(k[$ - 1].tique, taxa));
    foreach (q; q0 .. q1 + 1) r.chaves ~= ChaveLegada(cast(int) q, cast(float) avaliar(c, quadroParaTique(q, taxa)));
    r.perda = "Bézier, interpolações misturadas ou chaves fora do quadro: uma chave Linear por quadro, "
        ~ "igual nos quadros e reta entre eles";
    return r;
}

// --------------------------------------------------------------------------------------------
// Editor gráfico

enum ArrasteCurva { nenhum, pendente, chaves, alca, caixa }

final class EditorCurvas {
    Curva[] curvas;
    Taxa taxa;
    double t0 = 0, tpp;       /// tique na borda esquerda, tiques por pixel
    double v0 = -1.2, vpp;    /// valor na borda de baixo, valor por pixel
    float raio = 6, raioAlca = 5, folga = 3;
    Contagem ultimo;

    ArrasteCurva arraste;
    float sx, sy, cx0, cy0, cx1, cy1;
    bool botaoAntes, caixaSoma;
    size_t alcaCurva, alcaChave;
    bool alcaSaida;
    Foto antesDoArraste; /// só as curvas com chave selecionada (ou a da alça)
    long ultimoDt;
    double ultimoDv;
    Foto[] desfazerPilha, refazerPilha;

    // Resumo para desenhar com pouco zoom: mínimo e máximo do valor (com o casco das alças do
    // Bézier) e se há chave selecionada, em blocos de 2, 4, 8... trechos de cada curva.
    // Refeito quando `versao` muda (qualquer edição ou troca de seleção).
    enum BLOCO = 2;
    ulong versao, versaoPiramide = ulong.max;
    double[][][] pirMin, pirMax; /// [curva][nível][bloco]
    bool[][][] pirSel;           /// alguma chave selecionada dentro do bloco (sem as pontas)
    long reconstrucoes;
    bool[] sujas;        /// curvas cujo resumo precisa ser refeito
    bool todasSujas = true;

    /// Seleção ou várias curvas mudaram.
    void mudou() {
        ++versao;
        todasSujas = true;
    }

    /// Só a curva `ci` mudou.
    void mudou(size_t ci) {
        ++versao;
        if (sujas.length != curvas.length) todasSujas = true;
        else sujas[ci] = true;
    }

    void construirPiramide() {
        if (sujas.length != curvas.length) todasSujas = true;
        pirMin.length = pirMax.length = pirSel.length = sujas.length = curvas.length;
        foreach (ci, ref c; curvas) {
            if (!todasSujas && !sujas[ci]) continue;
            sujas[ci] = false;
            const k = c.chaves;
            pirMin[ci] = pirMax[ci] = null;
            pirSel[ci] = null;
            immutable size_t nseg = k.length > 0 ? k.length - 1 : 0;
            size_t nb = nseg / BLOCO;
            if (nb == 0) continue;
            double[] mn = new double[nb], mx = new double[nb];
            bool[] sl = new bool[nb];
            foreach (b; 0 .. nb) {
                double lo = double.infinity, hi = -double.infinity;
                bool s;
                foreach (i; b * BLOCO .. (b + 1) * BLOCO) {
                    lo = min(lo, k[i].valor, k[i + 1].valor);
                    hi = max(hi, k[i].valor, k[i + 1].valor);
                    if (k[i].interp == Interp.bezier) {
                        immutable sg = Segmento.de(k[i], k[i + 1]);
                        lo = min(lo, sg.y1, sg.y2);
                        hi = max(hi, sg.y1, sg.y2);
                    }
                    if (i > b * BLOCO) s |= k[i].sel;
                }
                mn[b] = lo;
                mx[b] = hi;
                sl[b] = s;
            }
            pirMin[ci] ~= mn;
            pirMax[ci] ~= mx;
            pirSel[ci] ~= sl;
            for (nb /= 2; nb > 0; nb /= 2) {
                const pm = pirMin[ci][$ - 1], pM = pirMax[ci][$ - 1];
                const ps = pirSel[ci][$ - 1];
                mn = new double[nb];
                mx = new double[nb];
                sl = new bool[nb];
                foreach (b; 0 .. nb) {
                    mn[b] = min(pm[2 * b], pm[2 * b + 1]);
                    mx[b] = max(pM[2 * b], pM[2 * b + 1]);
                    // a chave do meio do bloco é ponta dos dois filhos
                    sl[b] = ps[2 * b] || ps[2 * b + 1] || k[(2 * b + 1) * (BLOCO << (pirMin[ci].length - 1))].sel;
                }
                pirMin[ci] ~= mn;
                pirMax[ci] ~= mx;
                pirSel[ci] ~= sl;
            }
        }
        todasSujas = false;
        versaoPiramide = versao;
        ++reconstrucoes;
    }

    this(Curva[] curvas, Taxa taxa, float largura, float altura) {
        this.curvas = curvas;
        this.taxa = taxa;
        enquadrar(largura, altura);
    }

    /// Mostra todas as chaves, com 2,5% de margem no tempo e 10% no valor.
    void enquadrar(float largura, float altura) {
        long ini = long.max, fim = long.min;
        double lo = double.infinity, hi = -double.infinity;
        foreach (ref c; curvas)
            foreach (ref k; c.chaves) {
                ini = min(ini, k.tique);
                fim = max(fim, k.tique);
                lo = min(lo, k.valor);
                hi = max(hi, k.valor);
            }
        if (ini > fim) {
            ini = 0;
            fim = taxa.tiquesPorQuadro * 60;
        }
        if (fim == ini) fim = ini + taxa.tiquesPorQuadro;
        if (!(lo <= hi)) {
            lo = -1;
            hi = 1;
        }
        if (hi - lo < 1e-6) {
            lo -= 1;
            hi += 1;
        }
        tpp = (fim - ini) / (largura * 0.95);
        t0 = ini - largura * 0.025 * tpp;
        immutable double m = (hi - lo) * 0.1;
        vpp = (hi - lo + 2 * m) / altura;
        v0 = lo - m;
    }

    float xDe(double t) const { return cast(float)((t - t0) / tpp); }
    float yDe(double v, float altura) const { return cast(float)(altura - (v - v0) / vpp); }
    double tDe(float x) const { return t0 + x * tpp; }
    double vDe(float y, float altura) const { return v0 + (altura - y) * vpp; }

    /// Cópia de todas as curvas (para comparar estados).
    Curva[] foto() const {
        Curva[] r;
        foreach (ref c; curvas) r ~= c.dup;
        return r;
    }

    /// Cópia de algumas curvas: um passo de desfazer guarda só o que a edição toca.
    static struct Foto {
        size_t[] indices;
        Curva[] curvas;
    }

    Foto fotoDe(const size_t[] indices) const {
        Foto f;
        f.indices = indices.dup;
        foreach (i; indices) f.curvas ~= curvas[i].dup;
        return f;
    }

    size_t[] comSelecao() const {
        size_t[] r;
        foreach (i, ref c; curvas)
            foreach (ref k; c.chaves)
                if (k.sel) {
                    r ~= i;
                    break;
                }
        return r;
    }

    void aplicar(const Foto f) {
        foreach (j, ci; f.indices) {
            curvas[ci] = f.curvas[j].dup;
            mudou(ci);
        }
        mudou(); // a seleção das outras curvas pode ter sido a referência do resumo
    }

    void registrar(Foto antes) {
        if (!antes.indices.length) return;
        desfazerPilha ~= antes;
        refazerPilha = [];
    }

    bool desfazer() {
        if (!desfazerPilha.length) return false;
        auto f = desfazerPilha[$ - 1];
        refazerPilha ~= fotoDe(f.indices);
        aplicar(f);
        desfazerPilha = desfazerPilha[0 .. $ - 1];
        return true;
    }

    bool refazer() {
        if (!refazerPilha.length) return false;
        auto f = refazerPilha[$ - 1];
        desfazerPilha ~= fotoDe(f.indices);
        aplicar(f);
        refazerPilha = refazerPilha[0 .. $ - 1];
        return true;
    }

    size_t selecionadas() const {
        size_t n;
        foreach (ref c; curvas)
            foreach (ref k; c.chaves) n += k.sel;
        return n;
    }

    void limpar() {
        mudou();
        foreach (ref c; curvas)
            foreach (ref k; c.chaves) k.sel = k.selEntrada = k.selSaida = false;
    }

    /// Muda a interpolação dos trechos das chaves selecionadas (um passo de desfazer).
    void definirInterp(Interp i) {
        mudou();
        auto antes = fotoDe(comSelecao());
        foreach (ref c; curvas)
            foreach (ref k; c.chaves)
                if (k.sel) k.interp = i;
        registrar(antes);
    }

    /// Muda o modo das alças das selecionadas e recalcula as automáticas.
    void definirModo(ModoAlca m) {
        mudou();
        auto antes = fotoDe(comSelecao());
        foreach (ref c; curvas) {
            foreach (ref k; c.chaves)
                if (k.sel) k.modo = m;
            recalcularAuto(c);
        }
        registrar(antes);
    }

    /// A alça de entrada só vale se o trecho anterior é Bézier; a de saída, se o seguinte é.
    static bool alcaVisivel(const ChaveCurva[] k, size_t i, bool saida) {
        return saida ? i + 1 < k.length && k[i].interp == Interp.bezier : i > 0 && k[i - 1].interp == Interp.bezier;
    }

    bool acharAlca(float x, float y, float altura, out size_t ci, out size_t ki, out bool saida) {
        foreach (i, ref c; curvas)
            foreach (j, ref k; c.chaves) {
                if (!k.sel) continue;
                foreach (s; [false, true]) {
                    const a = s ? k.saida : k.entrada;
                    if (a.dt == 0 && a.dv == 0 || !alcaVisivel(c.chaves, j, s)) continue;
                    immutable float hx = xDe(k.tique + a.dt), hy = yDe(k.valor + a.dv, altura);
                    if (abs(hx - x) <= raioAlca && abs(hy - y) <= raioAlca) {
                        ci = i;
                        ki = j;
                        saida = s;
                        return true;
                    }
                }
            }
        return false;
    }

    bool acharChave(float x, float y, float altura, out size_t ci, out size_t ki) {
        float melhor = raio + 1;
        bool achou;
        foreach (i, ref c; curvas) {
            immutable ptrdiff_t a = trechoDe(c.chaves, tDe(x - raio));
            foreach (j; max(a, 0) .. c.chaves.length) {
                immutable float kx = xDe(c.chaves[j].tique);
                if (kx > x + raio) break;
                immutable float d = max(abs(kx - x), abs(yDe(c.chaves[j].valor, altura) - y));
                if (d <= raio && d < melhor) {
                    melhor = d;
                    ci = i;
                    ki = j;
                    achou = true;
                }
            }
        }
        return achou;
    }

    /// Faixa de deslocamento no tempo que mantém a ordem estrita das chaves (e tique >= 0), a
    /// partir de `antesDoArraste`. Só os pares selecionada/não selecionada limitam.
    void limitesMovimento(out long lo, out long hi) {
        lo = long.min;
        hi = long.max;
        foreach (ref c; antesDoArraste.curvas) {
            const k = c.chaves;
            foreach (j; 0 .. k.length) {
                if (!k[j].sel) continue;
                if (j == 0) lo = max(lo, -k[j].tique);
                else if (!k[j - 1].sel) lo = max(lo, k[j - 1].tique - k[j].tique + 1);
                if (j + 1 < k.length && !k[j + 1].sel) hi = min(hi, k[j + 1].tique - k[j].tique - 1);
            }
        }
    }

    /// Move as chaves selecionadas por (dt, dv) a partir de `antesDoArraste`, se a ordem no tempo
    /// continuar estrita em cada curva.
    bool moverChaves(long dt, double dv) {
        foreach (ref c; antesDoArraste.curvas) {
            const k = c.chaves;
            foreach (j; 0 .. k.length) {
                immutable long t = k[j].sel ? k[j].tique + dt : k[j].tique;
                if (j == 0 && t < 0) return false;
                if (j + 1 < k.length && (k[j + 1].sel ? k[j + 1].tique + dt : k[j + 1].tique) <= t) return false;
            }
        }
        foreach (j, ref c; antesDoArraste.curvas) {
            immutable ci = antesDoArraste.indices[j];
            curvas[ci].chaves = c.chaves.dup;
            foreach (ref k; curvas[ci].chaves)
                if (k.sel) {
                    k.tique += dt;
                    k.valor += dv;
                }
            recalcularAuto(curvas[ci]);
            mudou(ci);
        }
        return true;
    }

    void moverAlca(float x, float y, float altura) {
        mudou(alcaCurva);
        auto c = &curvas[alcaCurva];
        auto k = &c.chaves[alcaChave];
        double dt = tDe(x) - k.tique, dv = vDe(y, altura) - k.valor;
        if (alcaSaida) dt = max(dt, 0.0);
        else dt = min(dt, 0.0);
        if (k.modo == ModoAlca.automatico || k.modo == ModoAlca.limitado) k.modo = ModoAlca.alinhado;
        if (alcaSaida) k.saida = Alca(dt, dv);
        else k.entrada = Alca(dt, dv);
        if (k.modo == ModoAlca.alinhado && dt != 0) {
            // a outra alça segue com a mesma inclinação e o mesmo tamanho no tempo
            immutable double inc = dv / dt;
            if (alcaSaida) k.entrada = Alca(k.entrada.dt, k.entrada.dt * inc);
            else k.saida = Alca(k.saida.dt, k.saida.dt * inc);
        }
    }

    void quadro(EntradaQuadro e, float largura, float altura, Pincel p) {
        if (e.roda != 0 && e.mx >= 0 && e.mx <= largura && e.my >= 0 && e.my <= altura) {
            if (e.ctrl) {
                immutable double t = tDe(e.mx);
                tpp *= pow(1.25, -e.roda);
                t0 = t - e.mx * tpp;
            } else if (e.shift) t0 -= e.roda * 64 * tpp;
            else {
                immutable double v = vDe(e.my, altura);
                vpp *= pow(1.25, -e.roda);
                v0 = v - (altura - e.my) * vpp;
            }
        }
        if (e.apagar) {
            auto antes = fotoDe(comSelecao());
            foreach (ci; antes.indices) {
                ChaveCurva[] fica;
                foreach (k; curvas[ci].chaves)
                    if (!k.sel) fica ~= k;
                curvas[ci].chaves = fica;
                recalcularAuto(curvas[ci]);
            }
            registrar(antes);
        }
        immutable desceu = e.botao && !botaoAntes, subiu = !e.botao && botaoAntes;
        if (desceu || subiu || e.apagar) mudou(); // seleção ou estrutura
        if (desceu && e.mx >= 0 && e.mx <= largura && e.my >= 0 && e.my <= altura) {
            sx = e.mx;
            sy = e.my;
            size_t ci, ki;
            bool saida;
            if (acharAlca(e.mx, e.my, altura, ci, ki, saida)) {
                alcaCurva = ci;
                alcaChave = ki;
                alcaSaida = saida;
                antesDoArraste = fotoDe([ci]);
                arraste = ArrasteCurva.alca;
            } else if (acharChave(e.mx, e.my, altura, ci, ki)) {
                auto k = &curvas[ci].chaves[ki];
                if (e.ctrl) k.sel = !k.sel;
                else if (e.shift) k.sel = true;
                else if (!k.sel) {
                    limpar();
                    k.sel = true;
                }
                arraste = k.sel ? ArrasteCurva.pendente : ArrasteCurva.nenhum;
            } else {
                caixaSoma = e.shift || e.ctrl;
                if (!caixaSoma) limpar();
                arraste = ArrasteCurva.caixa;
                cx0 = cx1 = e.mx;
                cy0 = cy1 = e.my;
            }
        }
        if (e.botao && arraste == ArrasteCurva.pendente && (abs(e.mx - sx) > folga || abs(e.my - sy) > folga)) {
            arraste = ArrasteCurva.chaves;
            antesDoArraste = fotoDe(comSelecao());
            ultimoDt = 0;
            ultimoDv = 0;
        }
        if (e.botao && arraste == ArrasteCurva.chaves) {
            immutable double bruto = (e.mx - sx) * tpp;
            immutable long tpq = taxa.tiquesPorQuadro;
            long dt = e.alt ? cast(long) round(bruto) : cast(long) round(bruto / tpq) * tpq;
            // passar de uma vizinha para na última posição livre (no quadro, sem Alt)
            long lo, hi;
            limitesMovimento(lo, hi);
            if (!e.alt) {
                if (lo != long.min) lo = cast(long) ceil(cast(double) lo / tpq) * tpq;
                if (hi != long.max) hi = cast(long) floor(cast(double) hi / tpq) * tpq;
            }
            dt = clamp(dt, min(lo, 0L), max(hi, 0L));
            immutable double dv = -(e.my - sy) * vpp;
            if (moverChaves(dt, dv)) {
                ultimoDt = dt;
                ultimoDv = dv;
            } else moverChaves(ultimoDt, ultimoDv);
        }
        if (e.botao && arraste == ArrasteCurva.alca) moverAlca(e.mx, e.my, altura);
        if (e.botao && arraste == ArrasteCurva.caixa) {
            cx1 = e.mx;
            cy1 = e.my;
        }
        if (subiu) {
            if (arraste == ArrasteCurva.chaves || arraste == ArrasteCurva.alca) registrar(antesDoArraste);
            if (arraste == ArrasteCurva.caixa) {
                immutable x0 = min(cx0, cx1), x1 = max(cx0, cx1), y0 = min(cy0, cy1), y1 = max(cy0, cy1);
                foreach (ref c; curvas)
                    foreach (ref k; c.chaves) {
                        immutable x = xDe(k.tique), y = yDe(k.valor, altura);
                        if (x >= x0 && x <= x1 && y >= y0 && y <= y1) k.sel = true;
                    }
            }
            arraste = ArrasteCurva.nenhum;
        }
        botaoAntes = e.botao;
        desenhar(largura, altura, p);
    }

    static double passo(double unidadesPorPixel, double minimoPx) {
        immutable double alvo = unidadesPorPixel * minimoPx;
        immutable double base = pow(10.0, floor(log10(alvo)));
        foreach (f; [1.0, 2.0, 5.0, 10.0])
            if (f * base >= alvo) return f * base;
        return 10 * base;
    }

    /// Primitivas do último desenho, repetidas enquanto nada muda (curvas, seleção e vista).
    static struct Primitiva {
        ubyte tipo; // 0 linha, 1 losango, 2 retângulo cheio
        float a, b, c, d;
        uint cor;
        bool sel;
    }
    Primitiva[] memoria;
    ulong memVersao = ulong.max;
    double memT0, memTpp, memV0, memVpp;
    float memL, memA;
    long recalculos, repeticoes;

    void desenhar(float largura, float altura, Pincel p) {
        auto cont = new Contador;
        Pincel[2] alvo = [p, cont];
        void retangulo(float a, float b, float c, float d, uint cor, bool ch) { foreach (q; alvo) if (q) q.retangulo(a, b, c, d, cor, ch); }
        if (memVersao == versao && memT0 == t0 && memTpp == tpp && memV0 == v0 && memVpp == vpp && memL == largura && memA == altura) {
            ++repeticoes;
            foreach (ref m; memoria)
                foreach (q; alvo)
                    if (q) {
                        if (m.tipo == 0) q.linha(m.a, m.b, m.c, m.d, m.cor);
                        else if (m.tipo == 1) q.losango(m.a, m.b, m.c, m.cor, m.sel);
                        else q.retangulo(m.a, m.b, m.c, m.d, m.cor, true);
                    }
        } else {
            ++recalculos;
            memoria.length = 0;
            memoria.assumeSafeAppend();
            calcular(largura, altura);
            memVersao = versao;
            memT0 = t0;
            memTpp = tpp;
            memV0 = v0;
            memVpp = vpp;
            memL = largura;
            memA = altura;
            foreach (ref m; memoria)
                foreach (q; alvo)
                    if (q) {
                        if (m.tipo == 0) q.linha(m.a, m.b, m.c, m.d, m.cor);
                        else if (m.tipo == 1) q.losango(m.a, m.b, m.c, m.cor, m.sel);
                        else q.retangulo(m.a, m.b, m.c, m.d, m.cor, true);
                    }
        }
        if (arraste == ArrasteCurva.caixa)
            retangulo(min(cx0, cx1), min(cy0, cy1), max(cx0, cx1), max(cy0, cy1), 0x6030D0FF, false);
        ultimo = cont.c;
    }

    private void calcular(float largura, float altura) {
        if (versaoPiramide != versao || pirMin.length != curvas.length) construirPiramide();
        void linha(float a, float b, float c, float d, uint cor) { memoria ~= Primitiva(0, a, b, c, d, cor, false); }
        void losango(float a, float b, float r, uint cor, bool s) { memoria ~= Primitiva(1, a, b, r, 0, cor, s); }
        void retanguloCheio(float a, float b, float c, float d, uint cor) { memoria ~= Primitiva(2, a, b, c, d, cor, false); }

        // grade: quadros (1, 2, 5, 10... com >= 8 px) e valores (1, 2, 5 x 10^k com >= 16 px)
        immutable double pq = taxa.tiquesPorQuadro;
        immutable double passoQ = passo(tpp / pq, 8);
        for (double q = ceil(tDe(0) / pq / passoQ) * passoQ; ; q += passoQ) {
            immutable float x = xDe(q * pq);
            if (x > largura) break;
            linha(x, 0, x, altura, 0x30FFFFFF);
        }
        immutable double passoV = passo(vpp, 16);
        for (double v = ceil(vDe(altura, altura) / passoV) * passoV; ; v += passoV) {
            immutable float y = yDe(v, altura);
            if (y < 0) break;
            linha(0, y, largura, y, 0x30FFFFFF);
        }
        foreach (ci, ref c; curvas) {
            const k = c.chaves;
            if (!k.length) continue;
            immutable uint cor = 0xFF000000 | (0x3080FF + cast(uint) ci * 0x305020);
            // antes da primeira chave e depois da última: reta
            if (xDe(k[0].tique) > 0) linha(0, yDe(k[0].valor, altura), min(largura, xDe(k[0].tique)), yDe(k[0].valor, altura), cor);
            if (xDe(k[$ - 1].tique) < largura)
                linha(max(0.0f, xDe(k[$ - 1].tique)), yDe(k[$ - 1].valor, altura), largura, yDe(k[$ - 1].valor, altura), cor);
            // Trechos com menos de 1 px viram um traço vertical por coluna de pixel (mínimo e máximo
            // do trecho; no Bézier, o casco das alças), e as chaves não selecionadas, um losango a
            // cada `raio` px no máximo.
            int coluna = int.min;
            float xChave = -float.max;
            float cmin = 0, cmax = 0;
            void fechar() {
                // retângulo cheio de 1 px: sem a franja de suavização da linha, menos área a pintar
                if (coluna != int.min) retanguloCheio(coluna, cmin, coluna + 1, cmax + 1, cor);
                coluna = int.min;
            }
            void juntar(float x, float y0, float y1) {
                immutable int col = cast(int) floor(x);
                if (col != coluna) {
                    fechar();
                    coluna = col;
                    cmin = min(y0, y1);
                    cmax = max(y0, y1);
                } else {
                    cmin = min(cmin, y0, y1);
                    cmax = max(cmax, y0, y1);
                }
            }
            const pm = ci < pirMin.length ? pirMin[ci] : null, pM = ci < pirMax.length ? pirMax[ci] : null;
            const ps = ci < pirSel.length ? pirSel[ci] : null;
            size_t i = max(trechoDe(k, tDe(0)), 0);
            while (i < k.length) {
                immutable float xa = xDe(k[i].tique);
                if (xa > largura) break;
                immutable float ya = yDe(k[i].valor, altura);
                immutable int colK = cast(int) floor(xa);
                // losangos não selecionados a pelo menos `raio` px um do outro
                if (xa >= -raio && (k[i].sel || xa - xChave >= raio)) {
                    if (!k[i].sel) xChave = xa;
                    losango(xa, ya, raio, k[i].sel ? 0xFF30D0FF : cor, k[i].sel);
                    if (k[i].sel) {
                        foreach (lado; [false, true]) {
                            const a = lado ? k[i].saida : k[i].entrada;
                            if (a.dt == 0 && a.dv == 0 || !alcaVisivel(k, i, lado)) continue;
                            immutable float hx = xDe(k[i].tique + a.dt), hy = yDe(k[i].valor + a.dv, altura);
                            linha(xa, ya, hx, hy, 0xFFAAAAAA);
                            losango(hx, hy, raioAlca * 0.7f, 0xFFAAAAAA, false);
                        }
                    }
                }
                if (i + 1 >= k.length) break;
                immutable float xb = xDe(k[i + 1].tique), yb = yDe(k[i + 1].valor, altura);
                if (xb - xa < 1) {
                    // pula o maior bloco que começa aqui e termina na mesma coluna, sem selecionadas
                    size_t salto;
                    // só os níveis em que i é múltiplo do bloco (zeros à direita de i)
                    immutable size_t topo = pm.length == 0 || i % BLOCO ? 0
                        : min(pm.length, (i == 0 ? pm.length : bsf(i / BLOCO) + 1));
                    foreach_reverse (nivel; 0 .. topo) {
                        immutable size_t tam = BLOCO << nivel, b = i / tam;
                        if (b >= pm[nivel].length || ps[nivel][b] || xDe(k[i + tam].tique) >= colK + 1) continue;
                        juntar(xa, yDe(pM[nivel][b], altura), yDe(pm[nivel][b], altura));
                        salto = tam;
                        break;
                    }
                    if (salto) {
                        i += salto;
                        continue;
                    }
                    if (k[i].interp == Interp.bezier) {
                        immutable s = Segmento.de(k[i], k[i + 1]);
                        immutable float y1 = yDe(s.y1, altura), y2 = yDe(s.y2, altura);
                        juntar(xa, min(ya, yb, y1, y2), max(ya, yb, y1, y2));
                    } else juntar(xa, ya, yb);
                } else {
                    fechar();
                    final switch (k[i].interp) {
                        case Interp.constante:
                            linha(xa, ya, xb, ya, cor);
                            linha(xb, ya, xb, yb, cor);
                            break;
                        case Interp.linear:
                            linha(xa, ya, xb, yb, cor);
                            break;
                        case Interp.bezier:
                            const s = Segmento.de(k[i], k[i + 1]);
                            immutable int n = clamp(cast(int) ceil((xb - xa) / 4), 1, 64);
                            float px = xa, py = ya;
                            foreach (j; 1 .. n + 1) {
                                double tx, ty;
                                s.em(cast(double) j / n, tx, ty);
                                immutable float qx = xDe(tx), qy = yDe(ty, altura);
                                linha(px, py, qx, qy, cor);
                                px = qx;
                                py = qy;
                            }
                            break;
                    }
                }
                ++i;
            }
            fechar();
        }
    }
}

version (unittest) {
    import std.math : isClose;
    import std.random : Mt19937, uniform;
}

unittest {
    // réplica: valores conhecidos de cada modo
    const fr = [ChaveLegada(0, 0), ChaveLegada(10, 1), ChaveLegada(20, 0)];
    assert(avaliarLegado(fr, ModoLegado.Linear, 5) == 0.5f);
    assert(avaliarLegado(fr, ModoLegado.Stepped, 9.9f) == 0);
    assert(avaliarLegado(fr, ModoLegado.Nearest, 5) == 0 && avaliarLegado(fr, ModoLegado.Nearest, 5.1f) == 1);
    assert(avaliarLegado(fr, ModoLegado.Bezier, 5) == 0.5f);      // τ = 0,5: o "Bezier" original é linear
    assert(avaliarLegado(fr, ModoLegado.Linear, -3) == 0 && avaliarLegado(fr, ModoLegado.Linear, 30) == 0);
    assert(!tensaoSatura(0.5f) && !tensaoSatura(0) && !tensaoSatura(3) && tensaoSatura(5));
}

unittest {
    // conversão exata do original em todos os modos (Bezier com tensão até 10, que satura)
    auto gen = Mt19937(808);
    immutable long tpq = 11_760_000; // 60 FPS
    foreach (modo; [ModoLegado.Linear, ModoLegado.Stepped, ModoLegado.Cubic, ModoLegado.Bezier, ModoLegado.Nearest]) {
        foreach (rodada; 0 .. 20) {
            ChaveLegada[] fr;
            int q = 0;
            foreach (_; 0 .. 8) {
                fr ~= ChaveLegada(q, uniform(-1.0f, 1.0f, gen), uniform(0.0f, modo == ModoLegado.Bezier ? 10.0f : 1.0f, gen));
                q += uniform(1, 40, gen);
            }
            auto c = doLegado(fr, modo, Taxa(60, 1));
            foreach (j; 0 .. fr[$ - 1].quadro * 8 + 1) {
                immutable float f = j / 8.0f;
                immutable double e = abs(avaliar(c, cast(double) f * tpq) - avaliarLegado(fr, modo, f));
                assert(e < 2e-5, "conversão do original fora da tolerância");
            }
        }
    }
}

unittest {
    // Bézier resolvido no tempo bate com De Casteljau, e as alças automáticas dão inclinação contínua
    Curva c;
    c.chaves = [ChaveCurva(0, 0), ChaveCurva(100, 1), ChaveCurva(400, -1), ChaveCurva(450, 0.5)];
    foreach (ref k; c.chaves) k.modo = ModoAlca.automatico;
    recalcularAuto(c);
    foreach (i; 1 .. 3) {
        // inclinação dos dois lados da chave
        immutable double esq = c.chaves[i].entrada.dv / c.chaves[i].entrada.dt, dir = c.chaves[i].saida.dv / c.chaves[i].saida.dt;
        assert(isClose(esq, dir));
    }
    auto s = Segmento.de(c.chaves[1], c.chaves[2]);
    foreach (j; 0 .. 101) {
        immutable double t = 100 + 3.0 * j;
        double x, y;
        s.em(s.resolver(t), x, y);
        assert(abs(x - t) < 1e-6);
        assert(abs(avaliar(c, t) - y) < 1e-12);
    }
}

unittest {
    // limitado: nunca passa das chaves vizinhas (dados monótonos e com extremos, intervalos variados)
    auto gen = Mt19937(909);
    foreach (rodada; 0 .. 200) {
        Curva c;
        long t = 0;
        foreach (_; 0 .. 10) {
            c.chaves ~= ChaveCurva(t, uniform(-1.0, 1.0, gen));
            t += uniform(1, 200, gen) * 1000;
        }
        recalcularAuto(c);
        foreach (i; 0 .. c.chaves.length - 1) {
            immutable lo = min(c.chaves[i].valor, c.chaves[i + 1].valor), hi = max(c.chaves[i].valor, c.chaves[i + 1].valor);
            foreach (j; 0 .. 51) {
                immutable v = avaliar(c, c.chaves[i].tique + (c.chaves[i + 1].tique - c.chaves[i].tique) * j / 50.0);
                assert(v >= lo - 1e-9 && v <= hi + 1e-9, "limitado passou da chave");
            }
        }
    }
}

unittest {
    // editor: caixa, mover, alça alinhada, desfazer e refazer exatos
    auto t = Taxa(60, 1);
    Curva c;
    foreach (q; [0, 30, 60, 90, 120])
        c.chaves ~= ChaveCurva(quadroParaTique(q, t), q == 60 ? 1.0 : 0.0);
    recalcularAuto(c);
    auto ed = new EditorCurvas([c], t, 1000, 300);
    auto cont = new Contador;
    immutable float A = 300;
    EntradaQuadro em(float x, float y, bool b) { EntradaQuadro e; e.mx = x; e.my = y; e.botao = b; return e; }
    // caixa em volta das chaves 30 e 60
    ed.quadro(em(ed.xDe(quadroParaTique(20, t)), 5, true), 1000, A, cont);
    ed.quadro(em(ed.xDe(quadroParaTique(70, t)), A - 5, true), 1000, A, cont);
    ed.quadro(em(ed.xDe(quadroParaTique(70, t)), A - 5, false), 1000, A, cont);
    assert(ed.selecionadas == 2);
    const original = ed.foto();
    // mover 5 quadros para a direita e 0,25 para baixo
    immutable float x0 = ed.xDe(quadroParaTique(60, t)), y0 = ed.yDe(1.0, A);
    immutable float pq = cast(float)(t.tiquesPorQuadro / ed.tpp);
    ed.quadro(em(x0, y0, true), 1000, A, cont);
    ed.quadro(em(x0 + 5.2f * pq, y0 + cast(float)(0.25 / ed.vpp), true), 1000, A, cont);
    ed.quadro(em(x0 + 5.2f * pq, y0 + cast(float)(0.25 / ed.vpp), false), 1000, A, cont);
    assert(ed.curvas[0].chaves[2].tique == quadroParaTique(65, t));
    assert(abs(ed.curvas[0].chaves[2].valor - 0.75) < 1e-3 && ed.curvas[0].chaves[0].tique == 0);
    const movido = ed.foto();
    // alça de saída da chave 2 (selecionada): puxar para cima; a entrada segue alinhada
    immutable k = ed.curvas[0].chaves[2];
    immutable float hx = ed.xDe(k.tique + k.saida.dt), hy = ed.yDe(k.valor + k.saida.dv, A);
    ed.quadro(em(hx, hy, true), 1000, A, cont);
    ed.quadro(em(hx, hy - 40, true), 1000, A, cont);
    ed.quadro(em(hx, hy - 40, false), 1000, A, cont);
    immutable k2 = ed.curvas[0].chaves[2];
    assert(k2.modo == ModoAlca.alinhado);
    assert(isClose(k2.entrada.dv / k2.entrada.dt, k2.saida.dv / k2.saida.dt) && k2.saida.dv > 0);
    // desfazer duas vezes volta exatamente; refazer reaplica
    assert(ed.desfazer() && ed.curvas == movido);
    assert(ed.desfazer() && ed.curvas == original);
    assert(ed.refazer() && ed.curvas == movido);
}
