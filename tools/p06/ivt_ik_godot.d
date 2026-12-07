/**
P06: FABRIK e IK analítico de dois ossos, adaptados do Godot Engine para o protótipo de ossos.

Adaptado do Godot no commit 8bcb7986fa6b08727bac7d1db32920af445bf508 (catálogo da P02, decisão
"adaptar"; a nota pede reescrever a matemática em D com testes, sem copiar o arquivo):
  scene/resources/2d/skeleton/skeleton_modification_2d_fabrik.cpp
      SkeletonModification2DFABRIK::_execute, chain_backwards, chain_forwards
  scene/resources/2d/skeleton/skeleton_modification_2d_twoboneik.cpp
      SkeletonModification2DTwoBoneIK::_execute

Mudanças em relação ao original, que trabalha com Node2D, Transform2D e o ciclo de cena:
- FABRIK sobre as n+1 posições das juntas (a ponta do último osso incluída), não sobre os
  Transform2D dos nós. Os desvios saem do ângulo de cada segmento no fim.
- A parada usa a distância da ponta calculada na própria cadeia. No original, o laço mede a
  distância a partir do nó do último osso, que só é atualizado depois do laço: fora da
  tolerância, ele sempre roda as `chain_max_iterations`.
- Alvo fora do alcance e sem limites: a cadeia sai reta na direção do alvo de uma vez, como no
  artigo do FABRIK (Aristidou e Lasenby, 2011). O original chega ao mesmo ponto iterando.
- Limites por articulação (que o FABRIK 2D do Godot não tem) entram na passada para a frente:
  cada segmento é preso ao limite do seu osso antes de posicionar o próximo.
- Sem `magnet_position` nem `use_target_rotation`.
- Dois ossos: com o alvo mais perto que |L1 - L2|, o `acos` do original dá NaN e ele não muda
  a pose. Aqui o cosseno é preso a [-1, 1] e o braço dobra por inteiro na direção do alvo.
- Ângulos e distâncias em double.

Aviso original (Godot LICENSE.txt):
  Copyright (c) 2014-present Godot Engine contributors (see AUTHORS.md).
  Copyright (c) 2007-2014 Juan Linietsky, Ariel Manzur.

  Permission is hereby granted, free of charge, to any person obtaining a copy of this software
  and associated documentation files (the "Software"), to deal in the Software without
  restriction, including without limitation the rights to use, copy, modify, merge, publish,
  distribute, sublicense, and/or sell copies of the Software, and to permit persons to whom the
  Software is furnished to do so, subject to the following conditions:

  The above copyright notice and this permission notice shall be included in all copies or
  substantial portions of the Software.

  THE SOFTWARE IS PROVIDED "AS IS", WITHOUT WARRANTY OF ANY KIND, EXPRESS OR IMPLIED, INCLUDING
  BUT NOT LIMITED TO THE WARRANTIES OF MERCHANTABILITY, FITNESS FOR A PARTICULAR PURPOSE AND
  NONINFRINGEMENT. IN NO EVENT SHALL THE AUTHORS OR COPYRIGHT HOLDERS BE LIABLE FOR ANY CLAIM,
  DAMAGES OR OTHER LIABILITY, WHETHER IN AN ACTION OF CONTRACT, TORT OR OTHERWISE, ARISING FROM,
  OUT OF OR IN CONNECTION WITH THE SOFTWARE OR THE USE OR OTHER DEALINGS IN THE SOFTWARE.

SPDX-License-Identifier: MIT
*/
module ivt_ik_godot;

import std.math : acos, PI;
import std.algorithm : clamp;
import std.exception : enforce;
import ivt_ossos;

/// FABRIK sobre uma cadeia ligada. `partida` é a pose de onde a iteração começa.
///
/// `paradaOriginal` reproduz o laço do Godot para comparação: fora da tolerância na partida,
/// roda sempre `maxIteracoes`, e o alvo fora do alcance também é iterado.
ResultadoIk fabrik(const Esqueleto e, const double[] partida, const size_t[] cadeia, Vec alvo,
                   bool usarLimites, double tolerancia = 0.01, int maxIteracoes = 10,
                   bool paradaOriginal = false) {
    e.validarCadeia(cadeia);
    immutable n = cadeia.length;
    auto d = partida.dup;
    auto q = e.fk(d);
    auto comp = new double[n];
    auto p = new Vec[n + 1];
    foreach (k, i; cadeia) {
        comp[k] = e.ossos[i].comprimento;
        p[k] = q[i].posicao;
    }
    p[n] = q[cadeia[$ - 1]].ponta(comp[$ - 1]);
    immutable base = p[0];
    immutable anguloBase = e.anguloPai(q, cadeia[0]);
    immutable total = alcance(e, cadeia);
    immutable alcancavel = (alvo - base).comprimento <= total;

    // Passada para a frente (chain_forwards): raiz fixa, cada junta a `comp` da anterior.
    void paraFrente() {
        p[0] = base;
        double anguloAnterior = anguloBase;
        foreach (k; 0 .. n) {
            const o = e.ossos[cadeia[k]];
            auto dir = unitario(p[k + 1] - p[k], girar(Vec(1, 0), anguloAnterior + o.anguloRepouso));
            double ang = dir.angulo;
            if (usarLimites) {
                immutable desvio = limitar(embrulhar(ang - anguloAnterior - o.anguloRepouso), o.limite);
                ang = anguloAnterior + o.anguloRepouso + desvio;
                dir = girar(Vec(1, 0), ang);
            }
            p[k + 1] = p[k] + dir * comp[k];
            anguloAnterior = ang;
        }
    }

    // Passada para trás (chain_backwards): a ponta no alvo, cada junta a `comp` da seguinte.
    void paraTras() {
        p[n] = alvo;
        foreach_reverse (k; 0 .. n)
            p[k] = p[k + 1] + unitario(p[k] - p[k + 1]) * comp[k];
    }

    int it = 0;
    if (paradaOriginal) {
        if ((p[n] - alvo).comprimento > tolerancia)
            foreach (_; 0 .. maxIteracoes) {
                paraTras();
                paraFrente();
                ++it;
            }
    } else if (!alcancavel && !usarLimites) {
        foreach (k; 0 .. n)
            p[k + 1] = p[k] + unitario(alvo - p[k]) * comp[k];
    } else {
        while ((p[n] - alvo).comprimento > tolerancia && it < maxIteracoes) {
            paraTras();
            paraFrente();
            ++it;
        }
    }

    // Desvios a partir dos segmentos (a FK refaz as posições com os comprimentos exatos).
    double anguloAnterior = anguloBase;
    foreach (k, i; cadeia) {
        immutable ang = unitario(p[k + 1] - p[k], girar(Vec(1, 0), anguloAnterior + e.ossos[i].anguloRepouso)).angulo;
        d[i] = embrulhar(ang - anguloAnterior - e.ossos[i].anguloRepouso);
        if (usarLimites)
            d[i] = limitar(d[i], e.ossos[i].limite);
        anguloAnterior = anguloAnterior + e.ossos[i].anguloRepouso + d[i];
    }
    q = e.fk(d);
    return ResultadoIk(d, it, (q[cadeia[$ - 1]].ponta(comp[$ - 1]) - alvo).comprimento, alcancavel);
}

/// IK analítico de dois ossos (lei dos cossenos). `osso2` é filho de `osso1` e nasce na ponta dele.
/// `dobraInvertida` troca o lado do cotovelo (flip_bend_direction).
ResultadoIk doisOssos(const Esqueleto e, const double[] partida, size_t osso1, size_t osso2, Vec alvo,
                      bool dobraInvertida, bool usarLimites, double distanciaMinima = 0) {
    e.validarCadeia([osso1, osso2]);
    auto d = partida.dup;
    auto q = e.fk(d);
    immutable l1 = e.ossos[osso1].comprimento, l2 = e.ossos[osso2].comprimento;
    enforce(l1 > 0 && l2 > 0, "ossos sem comprimento");
    const dif = alvo - q[osso1].posicao;
    double dist = dif.comprimento;
    immutable angAlvo = dif.angulo;
    if (dist < distanciaMinima)
        dist = distanciaMinima;
    immutable alcancavel = dist <= l1 + l2;
    double mundo1, mundo2;
    if (!alcancavel) {
        mundo1 = mundo2 = angAlvo;
    } else {
        immutable dd = dist > 1e-12 ? dist : 1e-12;
        double a0 = acos(clamp((dd * dd + l1 * l1 - l2 * l2) / (2 * dd * l1), -1.0, 1.0));
        double a1 = acos(clamp((l1 * l1 + l2 * l2 - dist * dist) / (2 * l1 * l2), -1.0, 1.0));
        if (dobraInvertida) {
            a0 = -a0;
            a1 = -a1;
        }
        mundo1 = angAlvo - a0;
        mundo2 = mundo1 + (PI - a1);
    }
    d[osso1] = e.desvioPara(q, osso1, mundo1);
    if (usarLimites)
        d[osso1] = limitar(d[osso1], e.ossos[osso1].limite);
    q = e.fk(d);
    d[osso2] = e.desvioPara(q, osso2, mundo2);
    if (usarLimites)
        d[osso2] = limitar(d[osso2], e.ossos[osso2].limite);
    q = e.fk(d);
    return ResultadoIk(d, 0, (q[osso2].ponta(l2) - alvo).comprimento, alcancavel);
}

version (unittest) {
    import std.math : isClose;

    enum grau = PI / 180;

    Esqueleto braco(double l1 = 100, double l2 = 80, double l3 = 40) {
        Esqueleto e;
        e.ossos = [Osso(-1, Vec(10, 20), 0, l1), Osso(0, Vec(l1, 0), 0, l2), Osso(1, Vec(l2, 0), 0, l3)];
        return e;
    }
}

unittest {
    // FABRIK: alcança alvo alcançável; fora do alcance, a cadeia fica reta apontando para o alvo
    auto e = braco();
    auto r = fabrik(e, [0.0, 0, 0], [0, 1, 2], Vec(120, 150), false, 1e-6, 200);
    assert(r.alcancavel && r.distancia <= 1e-6, "fabrik não alcançou");
    r = fabrik(e, [0.0, 0, 0], [0, 1, 2], Vec(10, 520), false);
    assert(!r.alcancavel && r.iteracoes == 0);
    assert(isClose(r.desvios[0], PI / 2) && isClose(r.desvios[1], 0, 0, 1e-9) && isClose(r.desvios[2], 0, 0, 1e-9));
    assert(isClose(r.distancia, 500 - 220));
}

unittest {
    // FABRIK com limites: nenhum desvio fora do limite
    auto e = braco();
    e.ossos[1].limite = Limite(true, 0, 90 * grau);
    e.ossos[2].limite = Limite(true, -20 * grau, 20 * grau);
    foreach (alvo; [Vec(120, 150), Vec(-80, 40), Vec(60, -120), Vec(400, 400)]) {
        auto r = fabrik(e, [0.0, 0, 0], [0, 1, 2], alvo, true, 0.01, 50);
        foreach (i; 0 .. 3)
            assert(excesso(r.desvios[i], e.ossos[i].limite) == 0);
    }
}

unittest {
    // Dois ossos: alcança exatamente; dobra invertida dá o espelho; fora do alcance fica reto
    auto e = braco();
    auto r = doisOssos(e, [0.0, 0, 0], 0, 1, Vec(110, 110), false, false);
    assert(r.alcancavel && r.distancia < 1e-9);
    auto s = doisOssos(e, [0.0, 0, 0], 0, 1, Vec(110, 110), true, false);
    assert(s.distancia < 1e-9 && isClose(r.desvios[1], -s.desvios[1]));
    r = doisOssos(e, [0.0, 0, 0], 0, 1, Vec(400, 20), false, false);
    assert(!r.alcancavel && isClose(r.desvios[0], 0, 0, 1e-12) && isClose(r.desvios[1], 0, 0, 1e-12));
    // alvo mais perto que |L1 - L2|: dobra por inteiro, sem NaN
    r = doisOssos(e, [0.0, 0, 0], 0, 1, Vec(15, 20), false, false);
    import std.math : abs, isFinite;
    assert(isFinite(r.desvios[0]) && isFinite(r.desvios[1]) && isClose(abs(r.desvios[1]), PI));
}
