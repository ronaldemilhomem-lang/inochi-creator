/*
    Copyright © 2026, InochiVTuber contributors
    Distributed under the 2-Clause BSD License, see LICENSE file.
    SPDX-License-Identifier: BSD-2-Clause

    Q02 — casos que precisam de contexto OpenGL (Part, textura e deformação). Rodam só no
    Linux, com OpenGL por software (EGL + Mesa).
*/
module com_gl;

import geometria : novoNo;
import inochi2d;
import inmath;
import quadro;
import std.format : format;
import std.math : abs;

private Texture texturaDeTeste() {
    ubyte[] pixels;
    foreach (i; 0 .. 8 * 8)
        pixels ~= [cast(ubyte)(i * 3), cast(ubyte)(255 - i), 128, 255];
    return new Texture(pixels, 8, 8);
}

private MeshData quadradoDeformavel() {
    MeshData m;
    m.vertices = [vec2(0, 0), vec2(8, 0), vec2(8, 8), vec2(0, 8)];
    m.uvs = [vec2(0, 0), vec2(1, 0), vec2(1, 1), vec2(0, 1)];
    m.indices = [0, 1, 2, 0, 2, 3];
    return m;
}

Part parteDeTeste() {
    return new Part(quadradoDeformavel(), [texturaDeTeste()]);
}

void deformacaoEmPart() {
    auto parte = parteDeTeste();
    auto p = new Parameter("sorriso", false);
    auto b = cast(DeformationParameterBinding) p.getOrAddBinding(parte, "deform");
    exige(b !is null, "vínculo de deformação");
    b.update(vec2u(1, 0), [vec2(10, 0), vec2(10, 0), vec2(0, -4), vec2(0, -4)]);
    p.value = vec2(0.5, 0);
    parte.beginUpdate();
    p.update();
    parte.update();
    exigeIgual(parte.deformation.length, 4, "um deslocamento por vértice");
    exige(abs(parte.deformation[0].x - 5) < 1e-5 && abs(parte.deformation[2].y + 2) < 1e-5,
            format("metade da deformação: %s", parte.deformation));
    parte.beginUpdate();
    exigeIgual(parte.deformation[0], vec2(0, 0), "beginUpdate zera a deformação");
}

void inpComTextura() {
    auto puppet = new Puppet();
    auto parte = new Part(quadradoDeformavel(), [texturaDeTeste()], puppet.root);
    parte.name = "Rosto";
    puppet.rescanNodes();
    puppet.populateTextureSlots();
    auto bytes = inWriteINPPuppetMemory(puppet);
    auto r = inLoadINPPuppet(bytes);
    exigeIgual(inToJson(r), inToJson(puppet), "JSON idêntico após INP com textura");
    exigeIgual(r.textureSlots.length, 1, "uma textura");
    exigeIgual(r.textureSlots[0].getTextureData(), puppet.textureSlots[0].getTextureData(), "pixels idênticos");
    auto rosto = r.find!Part("Rosto");
    exige(rosto !is null && rosto.getMesh().vertices == quadradoDeformavel().vertices, "malha da Part");
}

/// Deformação usa a mesma spline dos valores (PAR-04: cubic(0, 0, 8, 10; 0,5) = 3,875) e o espelho do Creator.
void deformacaoCubicaEEspelho() {
    auto parte = parteDeTeste();
    auto p = new Parameter("piscar", false);
    p.axisPoints[0] = [0, 0.5, 1];
    auto b = cast(DeformationParameterBinding) p.getOrAddBinding(parte, "deform");
    float[3] chaves = [0, 8, 10];
    foreach (uint k; 0 .. 3)
        b.update(vec2u(k, 0), [vec2(chaves[k], 0), vec2(0, 2 * chaves[k]), vec2(0, 0), vec2(-chaves[k], chaves[k])]);
    b.interpolateMode = InterpolateMode.Cubic;
    p.value = vec2(0.25, 0);
    parte.beginUpdate();
    p.update();
    parte.update();
    auto d = parte.deformation;
    exige(abs(d[0].x - 3.875) < 1e-4 && abs(d[1].y - 7.75) < 1e-4 && abs(d[3].x + 3.875) < 1e-4,
            format("cúbica igual à dos valores: %s", d));
    b.interpolateMode = InterpolateMode.Linear;
    parte.beginUpdate();
    p.update();
    parte.update();
    exige(abs(parte.deformation[0].x - 4) < 1e-4, format("linear: %s", parte.deformation));

    b.scaleValueAt(vec2u(2, 0), 0, -1);
    auto espelhada = b.getValue(vec2u(2, 0));
    exigeIgual(espelhada.vertexOffsets[3], vec2(10, 10), "espelho no eixo X inverte só x");
    b.scaleValueAt(vec2u(2, 0), -1, 0.5);
    exigeIgual(b.getValue(vec2u(2, 0)).vertexOffsets[1], vec2(0, 10), "escala uniforme");
    exige(b.isCompatibleWithNode(parteDeTeste()), "compatível com Part de mesma contagem de vértices");
    exige(!b.isCompatibleWithNode(novoNo()), "incompatível com nó sem malha");
}

void deformacaoIdaEVolta() {
    auto puppet = new Puppet();
    auto parte = new Part(quadradoDeformavel(), [texturaDeTeste()], puppet.root);
    parte.name = "Boca";
    auto p = new Parameter("abrir", false);
    auto b = cast(DeformationParameterBinding) p.getOrAddBinding(parte, "deform");
    b.update(vec2u(1, 0), [vec2(0.5, -1), vec2(0, 0), vec2(2.25, 3), vec2(-4, 0.125)]);
    puppet.parameters ~= p;
    puppet.rescanNodes();
    puppet.populateTextureSlots();
    auto r = inLoadINPPuppet(inWriteINPPuppetMemory(puppet));
    auto rb = cast(DeformationParameterBinding) r.parameters[0].getBinding(r.find!Part("Boca"), "deform");
    exige(rb !is null, "vínculo de deformação recarregado e ligado à Part");
    auto valor = rb.getValue(vec2u(1, 0));
    exigeIgual(valor.vertexOffsets.size(), 4, "um deslocamento por vértice");
    foreach (i; 0 .. 4)
        exigeIgual(valor.vertexOffsets[i], b.getValue(vec2u(1, 0)).vertexOffsets[i], format("vértice %s", i));
    // getOrAddBinding já marca a chave do valor 0 (ver gestao_de_vinculos); as duas precisam voltar iguais.
    exige(rb.isSet(vec2u(1, 0)) && rb.isSet(vec2u(0, 0)) == b.isSet(vec2u(0, 0)), "quais chaves estão definidas");
    exigeIgual(inToJson(r), inToJson(puppet), "JSON idêntico");
}

Caso[] casos() {
    return [
        Caso("GL-01", "parametros", "deformacao_em_part", Tipo.comportamento, true, &deformacaoEmPart),
        Caso("GL-02", "serializacao", "inp_com_textura", Tipo.comportamento, true, &inpComTextura),
        Caso("GL-03", "parametros", "deformacao_cubica_e_espelho", Tipo.comportamento, true, &deformacaoCubicaEEspelho),
        Caso("GL-04", "serializacao", "deformacao_ida_e_volta", Tipo.comportamento, true, &deformacaoIdaEVolta),
    ];
}
