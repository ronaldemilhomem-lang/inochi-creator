/*
    Copyright © 2026, InochiVTuber contributors
    Distributed under the 2-Clause BSD License, see LICENSE file.
    SPDX-License-Identifier: BSD-2-Clause

    Q02 — parâmetros: mapeamento, pontos de eixo, vínculos, interpolação, mesclagem e
    deformações do SDK fixado.
*/
module parametros;

import geometria : novoNo;
import inochi2d;
import inmath;
import quadro;
import std.format : format;
import std.math : abs, isNaN;

private Parameter param1D(float[] pontos = [0, 1]) {
    auto p = new Parameter("teste", false);
    p.min = vec2(0, 0);
    p.max = vec2(1, 1);
    p.axisPoints[0] = pontos.dup;
    return p;
}

private ValueParameterBinding vinculoTx(Parameter p, Node n) {
    return cast(ValueParameterBinding) p.getOrAddBinding(n, "transform.t.x");
}

/// Aplica o parâmetro ao nó e lê o deslocamento resultante em t.x.
private float aplicaTx(Parameter p, Node n, float valor) {
    p.value = vec2(valor, p.value.y);
    n.beginUpdate();
    p.update();
    return n.getValue("transform.t.x");
}

private float aplicaTx2D(Parameter p, Node n, vec2 valor) {
    p.value = valor;
    n.beginUpdate();
    p.update();
    return n.getValue("transform.t.x");
}

void mapeamento() {
    auto p = new Parameter("cabeça", false);
    p.min = vec2(-1, -1);
    p.max = vec2(1, 1);
    exigeIgual(p.mapValue(vec2(0, 0)), vec2(0.5, 0.5), "centro");
    exigeIgual(p.mapValue(vec2(2, -3)), vec2(1, 0), "fora da faixa é limitado");
    exigeIgual(p.unmapValue(vec2(0.25, 1)), vec2(-0.5, 1), "volta para a faixa");
    p.normalizedValue = vec2(0.75, 0.5);
    exigeIgual(p.value, vec2(0.5, 0), "normalizedValue grava");
    exigeIgual(p.normalizedValue, vec2(0.75, 0.5), "normalizedValue lê");
    exigeIgual(p.mapAxis(0, 0), 0.5f, "mapAxis");
    exigeIgual(p.unmapAxis(1, 0.25), -0.5f, "unmapAxis");
    exigeIgual(p.axisPoints[1], [0f], "1D tem um ponto no eixo y");
    exigeIgual(p.indexableName, "cabeça", "nome indexável");
}

void deslocamentoEntrePontos() {
    auto p = param1D([0, 0.5, 1]);
    vec2u i;
    vec2 o;
    p.findOffset(vec2(0.25, 0), i, o);
    exige(i.x == 0 && abs(o.x - 0.5) < 1e-6, format("0.25 → %s %s", i, o));
    p.findOffset(vec2(0.75, 0), i, o);
    exige(i.x == 1 && abs(o.x - 0.5) < 1e-6, format("0.75 → %s %s", i, o));
    p.findOffset(vec2(0.5, 0), i, o);
    exige(i.x == 1 && o.x == 0, format("no ponto → %s %s", i, o));
    p.findOffset(vec2(1, 0), i, o);
    exige(i.x == 1 && o.x == 1, format("no fim → %s %s", i, o));
    p.findOffset(vec2(1.5, 0), i, o);
    exige(i.x == 1 && abs(o.x - 2) < 1e-6, format("além do fim extrapola → %s %s", i, o));
}

void pontosDeEixo() {
    auto p = param1D();
    auto n = novoNo();
    auto b = vinculoTx(p, n);
    b.setValue(vec2u(0, 0), 2);
    b.setValue(vec2u(1, 0), 10);
    p.insertAxisPoint(0, 0.5);
    exige(b.values[0][0] == 2 && b.values[2][0] == 10 && !b.isSet(vec2u(1, 0)),
            format("o ponto novo entra na posição certa, sem valor definido: %s", b.values));
    exigePerto(aplicaTx(p, n, 0.25), 4, 1e-5, "a curva continua a mesma depois de inserir");
    p.insertAxisPoint(0, 0.25);
    exigeIgual(p.axisPoints[0], [0f, 0.25, 0.5, 1], "inserção mantém a ordem");
    exigeIgual(b.values.length, 4, "o vínculo cresce junto");
    exigeIgual(p.axisPointCount(0), 4, "contagem");
    p.deleteAxisPoint(0, 2);
    exigeIgual(p.axisPoints[0], [0f, 0.25, 1], "remoção");
    exigeIgual(b.values.length, 3, "o vínculo encolhe junto");
    exigeIgual(p.getClosestAxisPointIndex(0, 0.3), 1, "ponto mais próximo");
    exigeIgual(p.findClosestKeypoint(vec2(0.9, 0)), vec2u(2, 0), "keypoint mais próximo");
    exigeIgual(p.getClosestKeypointValue(vec2(0.2, 0)), vec2(0.25, 0), "valor do keypoint mais próximo");
    b.setValue(vec2u(0, 0), 1);
    b.setValue(vec2u(2, 0), 9);
    p.reverseAxis(0);
    exigeIgual(p.axisPoints[0], [0f, 0.75, 1], "inverter espelha as posições");
    exigeIgual(b.values[0][0], 9f, "inverter também inverte os valores");
}

void vinculoLinear() {
    auto p = param1D();
    auto n = novoNo();
    auto b = vinculoTx(p, n);
    b.setValue(vec2u(0, 0), 0);
    b.setValue(vec2u(1, 0), 10);
    exigePerto(aplicaTx(p, n, 0.25), 2.5, 1e-5, "um quarto");
    exigePerto(aplicaTx(p, n, 1), 10, 1e-5, "no fim");
    exigePerto(aplicaTx(p, n, 7), 10, 1e-5, "acima do máximo é limitado");
    p.active = false;
    exigePerto(aplicaTx(p, n, 0.5), 0, 1e-6, "parâmetro inativo não aplica");
}

void modosDeInterpolacao() {
    auto p = param1D([0, 0.5, 1]);
    auto n = novoNo();
    auto b = vinculoTx(p, n);
    b.setValue(vec2u(0, 0), 0);
    b.setValue(vec2u(1, 0), 5);
    b.setValue(vec2u(2, 0), 10);
    b.interpolateMode = InterpolateMode.Nearest;
    exigePerto(aplicaTx(p, n, 0.24), 0, 1e-6, "nearest abaixo da metade");
    exigePerto(aplicaTx(p, n, 0.25), 5, 1e-6, "nearest na metade sobe");
    b.interpolateMode = InterpolateMode.Cubic;
    // Nas bordas a spline repete o ponto final; só trechos internos reproduzem dados lineares.
    observa(format("cúbica em 0,25 com 3 pontos lineares (trecho de borda): %.4f", aplicaTx(p, n, 0.25)));
    auto q = param1D([0, 0.25, 0.5, 0.75, 1]);
    auto nq = novoNo();
    auto bq = vinculoTx(q, nq);
    foreach (uint k; 0 .. 5)
        bq.setValue(vec2u(k, 0), 2.5f * k);
    bq.interpolateMode = InterpolateMode.Cubic;
    exigePerto(aplicaTx(q, nq, 0.375), 3.75, 1e-5, "cúbica reproduz dados lineares em trecho interno");
    b.setValue(vec2u(1, 0), 8);
    auto cubica = aplicaTx(p, n, 0.25);
    b.interpolateMode = InterpolateMode.Linear;
    auto linear = aplicaTx(p, n, 0.25);
    exigePerto(linear, 4, 1e-5, "linear com pico");
    // Catmull-Rom com o ponto inicial repetido: cubic(0, 0, 8, 10; t = 0,5) = 3,875.
    exigePerto(cubica, 3.875, 1e-5, "cúbica no trecho de borda");
    observa(format("pico em 8: linear %.4f, cúbica %.4f em 0,25", linear, cubica));
}

void vinculo2D() {
    auto p = new Parameter("olhar", true);
    p.min = vec2(0, 0);
    p.max = vec2(1, 1);
    auto n = novoNo();
    auto b = vinculoTx(p, n);
    b.setValue(vec2u(0, 0), 0);
    b.setValue(vec2u(1, 0), 10);
    b.setValue(vec2u(0, 1), 20);
    b.setValue(vec2u(1, 1), 30);
    exigePerto(aplicaTx2D(p, n, vec2(0.5, 0.5)), 15, 1e-5, "bilinear no centro");
    exigePerto(aplicaTx2D(p, n, vec2(1, 0.25)), 15, 1e-5, "bilinear na borda");
    b.interpolateMode = InterpolateMode.Cubic;
    exigePerto(aplicaTx2D(p, n, vec2(0.5, 0.5)), 15, 1e-5, "bicúbica de dados lineares");
}

void reinterpolacao() {
    auto p = param1D([0, 0.5, 1]);
    auto n = novoNo();
    auto b = vinculoTx(p, n);
    b.unset(vec2u(0, 0));
    b.unset(vec2u(1, 0));
    exigeIgual(b.getSetCount(), 0, "nada definido");
    b.setValue(vec2u(0, 0), 2);
    b.setValue(vec2u(2, 0), 6);
    exige(!b.isSet(vec2u(1, 0)), "o meio continua não definido");
    exigePerto(b.values[1][0], 4, 1e-5, "o meio é interpolado");
    b.unset(vec2u(2, 0));
    exigePerto(b.values[2][0], 2, 1e-5, "um só ponto definido se propaga");
    b.reset(vec2u(0, 0));
    exige(b.isSet(vec2u(0, 0)) && b.values[0][0] == 0, "reset grava o padrão como definido");
    b.unset(vec2u(0, 0));
    exigeIgual(b.getSetCount(), 0, "sem pontos definidos");
    exigeIgual(b.values[1][0], 0f, "sem pontos definidos volta ao padrão");
}

void mesclagem() {
    auto p = param1D();
    p.value = vec2(0.2, 0.3);
    p.pushIOffset(vec2(0.1, 0.1), ParamMergeMode.Additive);
    p.pushIOffset(vec2(0.1, 0.1), ParamMergeMode.Additive);
    p.update();
    exige(abs(p.lastInternal.x - 0.4) < 1e-6 && abs(p.lastInternal.y - 0.5) < 1e-6,
            format("aditiva soma: %s", p.lastInternal));
    p.pushIOffset(vec2(2, 2), ParamMergeMode.Multiplicative);
    p.update();
    exigeIgual(p.lastInternal, vec2(0.4, 0.6), "multiplicativa com uma entrada");
    p.pushIOffset(vec2(0.7, 0.8), ParamMergeMode.Forced);
    exigeIgual(p.value, vec2(0.7, 0.8), "forçada grava o valor");
    p.update();
    exigeIgual(p.lastInternal, vec2(0.7, 0.8), "combinadores zerados após update");
    p.mergeMode = ParamMergeMode.Forced;
    p.pushIOffset(vec2(0.1, 0.2));
    exigeIgual(p.value, vec2(0.1, 0.2), "passthrough usa o modo do parâmetro");
}

/// Achado Q02-PAR-ZERO: num parâmetro 1D, o keypoint do zero só é marcado se o eixo y,
/// que não é usado, também mapear para 0.
void zeroEm1D() {
    auto p = new Parameter("x", false);
    p.min = vec2(-1, -1);
    p.max = vec2(1, 1);
    p.insertAxisPoint(0, 0.5);
    auto b = p.getOrAddBinding(novoNo(), "transform.t.x");
    observa(format("keypoint mais próximo de 0 vale %s", p.getKeypointValue(p.findClosestKeypoint(vec2(0, 0)))));
    exigeIgual(b.getSetCount(), 0, "com min.y = -1 nenhum keypoint é marcado (comportamento atual)");
}

/// Achado Q02-PAR-MEDIA: múltiplas entradas multiplicativas/ponderadas viram média simples.
void mesclagemPorMedia() {
    auto p = param1D();
    p.value = vec2(1, 1);
    p.pushIOffset(vec2(2, 2), ParamMergeMode.Multiplicative);
    p.pushIOffset(vec2(3, 3), ParamMergeMode.Multiplicative);
    p.update();
    observa(format("multiplicativa 2 e 3: %s (produto seria 6)", p.lastInternal.x));
    exigePerto(p.lastInternal.x, 2.5, 1e-6, "média, não produto (comportamento atual)");
    p.pushIOffset(vec2(2, 2), ParamMergeMode.Weighted, 1);
    p.pushIOffset(vec2(4, 4), ParamMergeMode.Weighted, 3);
    p.update();
    observa(format("ponderada (2;1) e (4;3): %s (média ponderada seria 3,5)", p.lastInternal.x));
    exigePerto(p.lastInternal.x, 7, 1e-6, "Σvw/n em vez de Σvw/Σw (comportamento atual)");
}

/// Achado Q02-PAR-EIXO: pushIOffsetAxis aditivo soma 1 no outro eixo (animação e automação).
void mesclagemPorEixo() {
    auto p = new Parameter("olhar", true);
    p.min = vec2(-10, -10);
    p.max = vec2(10, 10);
    p.value = vec2(0, 0);
    p.pushIOffsetAxis(0, 3, ParamMergeMode.Additive);
    p.update();
    observa(format("aditiva só no eixo x (+3): %s", p.lastInternal));
    exigeIgual(p.lastInternal, vec2(3, 1), "o eixo y recebe +1 (comportamento atual)");
    p.pushIOffsetAxis(1, 0.5, ParamMergeMode.Multiplicative);
    p.value = vec2(4, 4);
    p.update();
    exigeIgual(p.lastInternal, vec2(4, 2), "multiplicativa por eixo deixa o outro eixo com fator 1");
}

void espelharEExtrapolar() {
    auto p = param1D([0, 0.5, 1]);
    auto n = novoNo();
    auto b = vinculoTx(p, n);
    b.setValue(vec2u(2, 0), 6);
    b.scaleValueAt(vec2u(2, 0), 0, -1);
    exigeIgual(b.values[2][0], -6f, "t.x espelhado no eixo 0");
    b.setValue(vec2u(0, 0), 4);
    b.extrapolateValueAt(vec2u(2, 0), 0);
    exigeIgual(b.values[2][0], -4f, "extrapolar copia o oposto e espelha");
    auto ny = novoNo();
    auto by = cast(ValueParameterBinding) p.getOrAddBinding(ny, "transform.t.y");
    by.setValue(vec2u(2, 0), 6);
    by.scaleValueAt(vec2u(2, 0), 0, -1);
    exigeIgual(by.values[2][0], 6f, "t.y não espelha no eixo 0");
}

void copiaETrocaDeKeypoints() {
    auto p = param1D();
    auto a = vinculoTx(p, novoNo());
    auto b = vinculoTx(p, novoNo());
    a.setValue(vec2u(1, 0), 7);
    b.setValue(vec2u(0, 0), 3);
    a.copyKeypointToBinding(vec2u(1, 0), b, vec2u(1, 0));
    exige(b.isSet(vec2u(1, 0)) && b.values[1][0] == 7, "cópia");
    a.swapKeypointWithBinding(vec2u(1, 0), b, vec2u(0, 0));
    exige(a.values[1][0] == 3 && b.values[0][0] == 7, "troca");
}

void gestaoDeVinculos() {
    auto p = new Parameter("x", false);
    p.min = vec2(-1, 0);
    p.max = vec2(1, 1);
    p.insertAxisPoint(0, 0.5); // o 0 do usuário vira keypoint
    auto n = novoNo();
    auto b = p.getOrAddBinding(n, "transform.t.x");
    exige(p.getOrAddBinding(n, "transform.t.x") is b, "getOrAdd não duplica");
    exige(p.hasBinding(n, "transform.t.x") && p.hasAnyBinding(n), "hasBinding");
    exige(b.isSet(vec2u(1, 0)), "setZero marca o keypoint do valor 0");
    exigeIgual(b.getSetCount(), 1, "só o zero definido");
    exige(cast(DeformationParameterBinding) p.createBinding(n, "deform") !is null, "\"deform\" cria vínculo de deformação");
    p.removeBinding(b);
    exige(!p.hasAnyBinding(n), "remoção");
    exige(p.getBinding(n, "transform.t.x") is null, "getBinding depois da remoção");
}

void deformacaoAritmetica() {
    auto d = Deformation([vec2(1, 2), vec2(3, 4)]);
    exigeIgual(d.vertexOffsets.size(), 2, "tamanho");
    auto soma = d + d;
    exigeIgual(soma.vertexOffsets[1], vec2(6, 8), "soma");
    auto escala = d * 2f;
    exigeIgual(escala.vertexOffsets[0], vec2(2, 4), "escala escalar");
    auto eixo = d * vec2(-1, 1);
    exigeIgual(eixo.vertexOffsets[1], vec2(-3, 4), "escala por eixo");
    auto sub = d - vec2(1, 1);
    exigeIgual(sub.vertexOffsets[0], vec2(0, 1), "subtração de vetor");
    auto outra = Deformation([vec2(10, 20), vec2(30, 40)]);
    exigeIgual((outra - d).vertexOffsets[1], vec2(27, 36), "subtração de deformações");
    exigeIgual((2f * d).vertexOffsets[1], vec2(6, 8), "escalar à esquerda (usado na interpolação)");
    exigeIgual((d + vec2(1, 1)).vertexOffsets[0], vec2(2, 3), "soma de vetor");
    exigeIgual((d * outra).vertexOffsets[1], vec2(90, 160), "produto elemento a elemento");
    auto copia = Deformation(d.vertexOffsets);
    copia.vertexOffsets[0] = vec2(0, 0);
    exigeIgual(d.vertexOffsets[0], vec2(1, 2), "construir de outro vetor copia os dados");
    auto json = inToJson(outra);
    auto lida = inLoadJsonDataFromMemory!Deformation(json);
    exige(lida.vertexOffsets.size() == 2 && lida.vertexOffsets[1] == vec2(30, 40), "JSON ida e volta: " ~ json);
    d.clear(3);
    exige(d.vertexOffsets.size() == 3 && d.vertexOffsets[2] == vec2(0, 0), "clear zera e redimensiona");
}

/// Achado Q02-PAR-NEG: o menos unário de Deformation não compila se usado (template quebrado).
void deformacaoNegacao() {
    enum compila = __traits(compiles, { Deformation d; auto n = -d; });
    exige(!compila, "o operador unário passou a compilar: revisar o achado");
}


Caso[] casos() {
    return [
        Caso("PAR-01", "parametros", "mapeamento", Tipo.comportamento, false, &mapeamento),
        Caso("PAR-02", "parametros", "deslocamento_entre_pontos", Tipo.comportamento, false, &deslocamentoEntrePontos),
        Caso("PAR-03", "parametros", "pontos_de_eixo", Tipo.comportamento, false, &pontosDeEixo),
        Caso("PAR-04", "parametros", "vinculo_linear", Tipo.comportamento, false, &vinculoLinear),
        Caso("PAR-05", "parametros", "modos_de_interpolacao", Tipo.comportamento, false, &modosDeInterpolacao),
        Caso("PAR-06", "parametros", "vinculo_2d", Tipo.comportamento, false, &vinculo2D),
        Caso("PAR-07", "parametros", "reinterpolacao", Tipo.comportamento, false, &reinterpolacao),
        Caso("PAR-08", "parametros", "mesclagem", Tipo.comportamento, false, &mesclagem),
        Caso("PAR-09", "parametros", "mesclagem_por_media", Tipo.achado, false, &mesclagemPorMedia,
                "Q02-PAR-MEDIA: multiplicativa e ponderada usam média simples"),
        Caso("PAR-10", "parametros", "mesclagem_por_eixo", Tipo.achado, false, &mesclagemPorEixo,
                "Q02-PAR-EIXO: pushIOffsetAxis aditivo soma 1 no outro eixo"),
        Caso("PAR-11", "parametros", "espelhar_e_extrapolar", Tipo.comportamento, false, &espelharEExtrapolar),
        Caso("PAR-12", "parametros", "copia_e_troca_de_keypoints", Tipo.comportamento, false, &copiaETrocaDeKeypoints),
        Caso("PAR-13", "parametros", "gestao_de_vinculos", Tipo.comportamento, false, &gestaoDeVinculos),
        Caso("PAR-14", "parametros", "deformacao_aritmetica", Tipo.comportamento, false, &deformacaoAritmetica),
        Caso("PAR-16", "parametros", "zero_em_1d", Tipo.achado, false, &zeroEm1D,
                "Q02-PAR-ZERO: setZero em 1D depende do eixo y não usado"),
        Caso("PAR-15", "parametros", "deformacao_negacao", Tipo.achado, false, &deformacaoNegacao,
                "Q02-PAR-NEG: -Deformation não compila"),
    ];
}
