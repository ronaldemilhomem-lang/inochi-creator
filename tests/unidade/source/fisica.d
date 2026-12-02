/*
    Copyright © 2026, InochiVTuber contributors
    Distributed under the 2-Clause BSD License, see LICENSE file.
    SPDX-License-Identifier: BSD-2-Clause

    Q02 — física: SimplePhysics (pêndulo e pêndulo com mola) do SDK fixado, com relógio
    controlado quadro a quadro.
*/
module fisica;

import inochi2d;
import inmath;
import quadro;
import std.algorithm : map, maxElement, reduce;
import std.format : format;
import std.math : abs, isFinite;

private struct Cena {
    Puppet puppet;
    Node ancora;
    SimplePhysics fisica;
    Parameter param;
}

private Cena montaCena(PhysicsModel modelo = PhysicsModel.Pendulum, ParamMapMode modo = ParamMapMode.XY) {
    Cena c;
    c.puppet = new Puppet();
    c.ancora = new Node(c.puppet.root);
    c.ancora.name = "ancora";
    c.fisica = new SimplePhysics(c.ancora);
    c.fisica.name = "fisica";
    c.param = new Parameter("cabelo", true);
    c.param.min = vec2(-1, -1);
    c.param.max = vec2(1, 1);
    c.puppet.parameters ~= c.param;
    c.fisica.param = c.param;
    c.fisica.mapMode = modo;
    c.fisica.modelType = modelo; // reset() recria o sistema
    c.puppet.rescanNodes();
    relogioTeste = 0;
    inUpdate();
    return c;
}

private void quadroDe(ref Cena c, double dt) {
    relogioTeste += dt;
    inUpdate();
    c.puppet.update();
}

private void moveAncora(ref Cena c, float dx) {
    c.ancora.localTransform.translation.x += dx;
    c.ancora.transformChanged();
}

/// Degrau de 50 px na âncora antes do primeiro quadro; devolve o parâmetro x a cada quadro.
/// A contagem é por quadros inteiros, para que t = k/fps seja exato em todas as taxas.
private float[] degrau(PhysicsModel modelo, int fps, double segundos) {
    auto c = montaCena(modelo);
    float[] xs;
    moveAncora(c, 50);
    foreach (_; 0 .. cast(int)(segundos * fps)) {
        quadroDe(c, 1.0 / fps);
        xs ~= c.param.value.x;
    }
    return xs;
}

private bool finitos(float[] xs) {
    foreach (x; xs)
        if (!isFinite(x))
            return false;
    return true;
}

void repouso() {
    foreach (modelo; [PhysicsModel.Pendulum, PhysicsModel.SpringPendulum]) {
        auto c = montaCena(modelo);
        foreach (_; 0 .. 120)
            quadroDe(c, 1.0 / 60);
        exige(abs(c.param.value.x) < 1e-4 && abs(c.param.value.y) < 1e-4,
                format("%s fora do repouso: %s", modelo, c.param.value));
    }
}

void respostaEAmortecimento() {
    foreach (modelo; [PhysicsModel.Pendulum, PhysicsModel.SpringPendulum]) {
        auto xs = degrau(modelo, 60, 6);
        exige(finitos(xs), "valores não finitos");
        auto pico = xs.map!(x => abs(x)).maxElement;
        auto fim = xs[$ - 30 .. $].map!(x => abs(x)).maxElement;
        observa(format("%s: pico |x| = %.4f, último 0,5 s = %.5f", modelo, pico, fim));
        exige(pico > 0.05, format("%s não reagiu ao deslocamento (pico %s)", modelo, pico));
        exige(fim < pico * 0.05, format("%s não amorteceu (pico %s, fim %s)", modelo, pico, fim));
    }
}

void determinismo() {
    foreach (modelo; [PhysicsModel.Pendulum, PhysicsModel.SpringPendulum])
        exige(degrau(modelo, 60, 2) == degrau(modelo, 60, 2), format("%s não é determinístico", modelo));
}

void taxasDeQuadros() {
    foreach (modelo; [PhysicsModel.Pendulum, PhysicsModel.SpringPendulum]) {
        float[] finais;
        string[] linha;
        foreach (fps; [15, 24, 30, 60, 120]) {
            auto xs = degrau(modelo, fps, 3);
            exige(finitos(xs), format("%s a %s FPS: não finito", modelo, fps));
            auto terco = xs[fps / 3 - 1]; // t = 1/3 s é quadro exato em todas as taxas
            finais ~= terco;
            linha ~= format("%s FPS %.6f", fps, terco);
        }
        auto dispersao = finais.maxElement - finais.reduce!((a, b) => a < b ? a : b);
        observa(format("%s em t = 1/3 s: %s; dispersão %.2e", modelo, linha, dispersao));
        // O subpasso fixo de 0,01 s torna o resultado praticamente independente da taxa.
        exige(dispersao < 1e-3, format("%s: dispersão %.2e entre taxas de quadros", modelo, dispersao));
    }
}

void pausaLonga() {
    auto c = montaCena();
    moveAncora(c, 50);
    quadroDe(c, 1.0 / 60);
    quadroDe(c, 1000); // o passo é limitado a 10 s, em subpassos de 0,01 s
    exige(isFinite(c.param.value.x) && abs(c.param.value.x) < 1e-3,
            format("após pausa longa: %s", c.param.value));
    auto antes = c.param.value;
    quadroDe(c, 0);
    exige(c.param.value == antes, "passo zero não muda o estado");
}

/// Entrada extrema: a âncora salta 1e6 px num quadro. Devolve o valor do parâmetro em 2 s e 20 s.
private vec2[2] saltoExtremo(PhysicsModel modelo, ref float[] xs) {
    auto c = montaCena(modelo);
    quadroDe(c, 1.0 / 60);
    moveAncora(c, 1e6);
    vec2[2] amostras;
    foreach (i; 0 .. 1200) {
        quadroDe(c, 1.0 / 60);
        xs ~= c.param.value.x;
        xs ~= c.param.value.y;
        if (i == 119)
            amostras[0] = c.param.value;
    }
    amostras[1] = c.param.value;
    return amostras;
}

void entradaExtrema() {
    float[] xs;
    auto v = saltoExtremo(PhysicsModel.Pendulum, xs);
    observa(format("pêndulo após salto de 1e6 px: %s em 2 s, %s em 20 s", v[0], v[1]));
    exige(finitos(xs), "pêndulo produziu valor não finito");
    // Resíduo constante pela precisão do float32 em coordenadas de 1e6 px.
    exige(abs(v[0].x) < 1e-2 && abs(v[0].y) < 1e-2 && v[0] == v[1], "pêndulo em repouso já em 2 s");
}

/// Achado Q02-FIS-MOLA: o pêndulo com mola sai muito da faixa do parâmetro após entrada extrema.
void entradaExtremaMola() {
    float[] xs;
    auto v = saltoExtremo(PhysicsModel.SpringPendulum, xs);
    observa(format("mola após salto de 1e6 px: %s em 2 s, %s em 20 s (faixa do parâmetro: [-1, 1])", v[0], v[1]));
    exige(finitos(xs), "mola produziu valor não finito");
    exige(abs(v[0].x) > 1 || abs(v[0].y) > 1, "em 2 s o valor ainda está fora da faixa (comportamento atual)");
    exige(abs(v[1].x) < 1e-2 && abs(v[1].y) < 1e-2, "em 20 s volta ao repouso");
}

void modosDeMapeamento() {
    struct Esperado {
        ParamMapMode modo;
        vec2 valor;
    }

    foreach (e; [Esperado(ParamMapMode.XY, vec2(0, 0)), Esperado(ParamMapMode.YX, vec2(0, 0)),
            Esperado(ParamMapMode.AngleLength, vec2(0, 1)), Esperado(ParamMapMode.LengthAngle, vec2(1, 0))]) {
        auto c = montaCena(PhysicsModel.Pendulum, e.modo);
        foreach (_; 0 .. 10)
            quadroDe(c, 1.0 / 60);
        exige(abs(c.param.value.x - e.valor.x) < 1e-4 && abs(c.param.value.y - e.valor.y) < 1e-4,
                format("%s em repouso: %s (esperado %s)", e.modo, c.param.value, e.valor));
    }
}

void valoresDaFisica() {
    auto c = montaCena();
    auto f = c.fisica;
    foreach (chave; ["gravity", "length", "frequency", "angleDamping", "lengthDamping", "outputScale.x", "outputScale.y"])
        exige(f.hasParam(chave), "hasParam " ~ chave);
    exige(f.hasParam("transform.t.x"), "herda os parâmetros de transformação");
    f.beginUpdate();
    f.setValue("gravity", 2);
    f.setValue("length", 10);
    exigePerto(f.getGravity(), 1.0 * 2 * 9.8 * 1000, 1e-2, "gravidade final = própria × deslocamento × puppet × px/m");
    exigePerto(f.getLength(), 110, 1e-5, "comprimento soma");
    exigeIgual(f.getDefaultValue("gravity"), 1f, "padrão de gravidade");
    exigeIgual(f.getDefaultValue("length"), 0f, "padrão de comprimento");
    exigeIgual(f.getDefaultValue("transform.s.x"), 1f, "padrão herdado");
    f.beginUpdate();
    exigeIgual(f.getValue("gravity"), 1f, "beginUpdate zera os deslocamentos");
    exigeIgual(f.getAffectedParameters(), [c.param], "parâmetro afetado");
    f.param = null;
    quadroDe(c, 1.0 / 60);
    exige(f.getAffectedParameters().length == 0, "sem parâmetro, sem saída");
}

Caso[] casos() {
    return [
        Caso("FIS-01", "fisica", "repouso", Tipo.comportamento, false, &repouso),
        Caso("FIS-02", "fisica", "resposta_e_amortecimento", Tipo.comportamento, false, &respostaEAmortecimento),
        Caso("FIS-03", "fisica", "determinismo", Tipo.comportamento, false, &determinismo),
        Caso("FIS-04", "fisica", "taxas_de_quadros", Tipo.comportamento, false, &taxasDeQuadros),
        Caso("FIS-05", "fisica", "pausa_longa", Tipo.comportamento, false, &pausaLonga),
        Caso("FIS-06", "fisica", "entrada_extrema", Tipo.comportamento, false, &entradaExtrema),
        Caso("FIS-09", "fisica", "entrada_extrema_mola", Tipo.achado, false, &entradaExtremaMola,
                "Q02-FIS-MOLA: pêndulo com mola passa segundos muito fora da faixa após entrada extrema"),
        Caso("FIS-07", "fisica", "modos_de_mapeamento", Tipo.comportamento, false, &modosDeMapeamento),
        Caso("FIS-08", "fisica", "valores_da_fisica", Tipo.comportamento, false, &valoresDaFisica),
    ];
}
