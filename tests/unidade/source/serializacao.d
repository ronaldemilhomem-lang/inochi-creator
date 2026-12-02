/*
    Copyright © 2026, InochiVTuber contributors
    Distributed under the 2-Clause BSD License, see LICENSE file.
    SPDX-License-Identifier: BSD-2-Clause

    Q02 — serialização: MeshData, Transform, puppet em JSON e INP (sem texturas) e as
    funções binárias do formato, no SDK fixado.
*/
module serializacao;

import inochi2d;
import inochi2d.fmt.binfmt;
import inmath;
import quadro;
import std.algorithm : canFind;
import std.array : replace;
import std.bitmanip : nativeToBigEndian;
import std.file : mkdirRecurse, readText, rmdirRecurse, tempDir, write;
import std.format : format;
import std.path : buildPath;
import std.process : thisProcessID;

private MeshData malhaCompleta() {
    MeshData m;
    m.vertices = [vec2(0, 0), vec2(10, 0), vec2(10, 10), vec2(0, 10)];
    m.uvs = [vec2(0, 0), vec2(1, 0), vec2(1, 1), vec2(0, 1)];
    m.indices = [0, 1, 2, 0, 2, 3];
    m.origin = vec2(5, 5);
    m.gridAxes = [[0f, 5, 10], [0f, 5, 10]];
    return m;
}

/// Puppet sem Part (não precisa de OpenGL): hierarquia, física, parâmetros 1D e 2D e vínculos.
Puppet puppetDeTeste() {
    auto p = new Puppet();
    p.meta.name = "Teste Q02 — ação";
    p.meta.artist = "InochiVTuber";
    p.physics.gravity = 9.8;
    auto cabeca = new Node(p.root);
    cabeca.name = "Cabeça";
    cabeca.localTransform = Transform(vec3(10, -20, 0), vec3(0, 0, 0.25), vec2(1.5, 1.5));
    auto fisica = new SimplePhysics(cabeca);
    fisica.name = "Cabelo";
    fisica.modelType = PhysicsModel.SpringPendulum;
    fisica.mapMode = ParamMapMode.AngleLength;
    fisica.length = 80;
    auto olhar = new Parameter("Olhar", true);
    olhar.min = vec2(-1, -1);
    olhar.max = vec2(1, 1);
    olhar.insertAxisPoint(0, 0.5);
    auto vx = cast(ValueParameterBinding) olhar.getOrAddBinding(cabeca, "transform.t.x");
    vx.setValue(vec2u(0, 0), -5);
    vx.setValue(vec2u(2, 1), 7);
    vx.interpolateMode = InterpolateMode.Cubic;
    auto boca = new Parameter("Boca", false);
    boca.mergeMode = ParamMergeMode.Additive;
    auto vy = cast(ValueParameterBinding) boca.getOrAddBinding(cabeca, "transform.s.y");
    vy.setValue(vec2u(1, 0), 1.25);
    vy.interpolateMode = InterpolateMode.Nearest;
    p.parameters ~= [olhar, boca];
    fisica.param = boca;
    p.rescanNodes();
    return p;
}

void malhaIdaEVolta() {
    auto m = malhaCompleta();
    auto json = inToJson(m);
    auto r = inLoadJsonDataFromMemory!MeshData(json);
    exigeIgual(r.vertices, m.vertices, "vértices");
    exigeIgual(r.uvs, m.uvs, "UVs");
    exigeIgual(r.indices, m.indices, "índices");
    exigeIgual(r.origin, m.origin, "origem");
    exigeIgual(r.gridAxes, m.gridAxes, "eixos da grade");
    exigeIgual(inToJson(r), json, "segunda serialização idêntica");
    MeshData semUv;
    semUv.vertices = [vec2(1, 2), vec2(3, 4), vec2(5, 6)];
    semUv.indices = [0, 1, 2];
    auto jsonSemUv = inToJson(semUv);
    exige(!jsonSemUv.canFind("\"uvs\"") && !jsonSemUv.canFind("grid_axes"), "campos vazios omitidos: " ~ jsonSemUv);
    exige(inLoadJsonDataFromMemory!MeshData(jsonSemUv).uvs.length == 0, "sem UVs volta sem UVs");
}

void transformacaoIdaEVolta() {
    auto t = Transform(vec3(1.5, -2, 3), vec3(0.1, 0.2, 0.3), vec2(2, 0.5));
    auto json = inToJson(t);
    exige(json.canFind("\"trans\"") && json.canFind("\"rot\"") && json.canFind("\"scale\""), "chaves: " ~ json);
    auto r = inLoadJsonDataFromMemory!Transform(json);
    exige(r.translation == t.translation && r.rotation == t.rotation && r.scale == t.scale, "valores");
}

void puppetJsonIdaEVolta() {
    auto p = puppetDeTeste();
    auto json = inToJson(p);
    auto r = inLoadJSONPuppet(json);
    exigeIgual(inToJson(r), json, "JSON idêntico após recarregar");
    exigeIgual(r.parameters.length, 2, "parâmetros");
    auto olhar = r.parameters[0];
    exigeIgual(olhar.axisPoints[0], [0f, 0.5, 1], "pontos de eixo");
    auto vx = cast(ValueParameterBinding) olhar.bindings[0];
    exige(vx !is null && vx.values[2][1] == 7 && vx.isSet(vec2u(2, 1)), "valor do vínculo");
    exigeIgual(vx.interpolateMode, InterpolateMode.Cubic, "modo de interpolação");
    exige(vx.getNode() !is null && vx.getNode().name == "Cabeça", "o vínculo aponta para o nó pelo uuid");
    exigeIgual(r.parameters[1].mergeMode, ParamMergeMode.Additive, "modo de mesclagem");
    auto fisica = r.find!SimplePhysics("Cabelo");
    exige(fisica !is null, "física encontrada");
    exige(fisica.modelType == PhysicsModel.SpringPendulum && fisica.mapMode == ParamMapMode.AngleLength
            && fisica.length == 80, "propriedades da física");
    exige(fisica.param is r.parameters[1], "física ligada ao parâmetro pelo uuid");
    exigeIgual(r.meta.name, "Teste Q02 — ação", "metadados Unicode");
}

void puppetInpIdaEVolta() {
    auto p = puppetDeTeste();
    p.extData["com.inochivtuber.teste"] = cast(ubyte[]) "{\"x\":1}";
    auto bytes = inWriteINPPuppetMemory(p);
    exige(inVerifyMagicBytes(bytes), "magia do INP");
    auto r = inLoadINPPuppet(bytes);
    exigeIgual(inToJson(r), inToJson(p), "JSON idêntico após INP");
    exigeIgual(cast(string) r.extData["com.inochivtuber.teste"], "{\"x\":1}", "seção estendida");
    exigeIgual(r.textureSlots.length, 0, "sem texturas");
    exigeIgual(inWriteINPPuppetMemory(r), bytes, "regravação idêntica byte a byte");
}

void camposDesconhecidosEOpcionais() {
    auto json = inToJson(malhaCompleta()).replace("\"indices\"", "\"campo_futuro\":[1,2,3],\"indices\"");
    auto m = inLoadJsonDataFromMemory!MeshData(json);
    exigeIgual(m.indices.length, 6, "campo desconhecido ignorado");
    auto p = inToJson(puppetDeTeste());
    auto r = inLoadJSONPuppet(p.replace("\"meta\":{", "\"meta\":{\"desconhecido\":true,"));
    exigeIgual(r.meta.artist, "InochiVTuber", "puppet com campo desconhecido");
    auto minima = inLoadJsonDataFromMemory!MeshData("{\"verts\":[0,0,1,0,0,1],\"indices\":[0,1,2]}");
    exige(minima.uvs.length == 0 && minima.origin == vec2(0, 0) && minima.gridAxes.length == 0, "opcionais com padrão");
}

/// Achado Q02-SER-MODO (parte 1): o carregamento aceita modos que a interpolação não implementa.
void recusaModoSemInterpolacao() {
    auto json = inToJson(puppetDeTeste());
    exige(json.canFind("\"interpolate_mode\":\"Cubic\""), "modo serializado pelo nome");
    foreach (modo; ["Stepped", "Bezier"]) {
        string erro;
        try
            inLoadJSONPuppet(json.replace("\"interpolate_mode\":\"Cubic\"", "\"interpolate_mode\":\"" ~ modo ~ "\""));
        catch (Exception e)
            erro = e.msg;
        exige(erro.canFind("Unsupported interpolation mode"), modo ~ " recusado com erro no carregamento (ADR-007)");
    }
    auto r = inLoadJSONPuppet(json);
    auto vx = cast(ValueParameterBinding) r.parameters[0].bindings[0];
    exigeIgual(vx.interpolateMode, InterpolateMode.Cubic, "modo implementado continua carregando");
    bool recusado;
    try
        vx.interpolateMode = InterpolateMode.Stepped;
    catch (Exception e)
        recusado = true;
    exige(recusado, "atribuir Stepped a um vínculo é recusado");
    exigeIgual(vx.interpolateMode, InterpolateMode.Cubic, "o modo anterior é mantido após a recusa");
}

/// Achado Q02-SER-TIPO: nó de tipo desconhecido é descartado em silêncio, com a subárvore.
void recusaTipoDeNoDesconhecido() {
    auto p = puppetDeTeste();
    auto filhoDaFisica = new Node(p.find!SimplePhysics("Cabelo"));
    filhoDaFisica.name = "Mecha";
    auto original = inToJson(p);
    string erro;
    try
        inLoadJSONPuppet(original.replace("\"type\":\"SimplePhysics\"", "\"type\":\"NoDoFuturo\""));
    catch (Exception e)
        erro = e.msg;
    exige(erro.canFind("NoDoFuturo"), "nó desconhecido recusado com erro que o nomeia, em vez de sumir (ADR-007)");
    auto r = inLoadJSONPuppet(original);
    exige(r.find!Node("Cabelo") !is null && r.find!Node("Mecha") !is null, "com tipos conhecidos, o nó e o filho carregam");
    exigeIgual(r.parameters.length, 2, "o resto do modelo carrega");
}

void formatoBinario() {
    ubyte[] magia = cast(ubyte[]) "TRNSRTS\0";
    exige(inVerifyMagicBytes(magia ~ cast(ubyte[]) "resto"), "magia válida");
    exige(!inVerifyMagicBytes(cast(ubyte[]) "TRNSRTSX123"), "magia inválida");
    exige(inVerifySection(cast(ubyte[]) "TEX_SECT", cast(ubyte[]) "TEX_SECT"), "seção");
    exige(!inVerifySection(cast(ubyte[]) "EXT_SECT", cast(ubyte[]) "TEX_SECT"), "outra seção");
    uint valor;
    ubyte[] grande = nativeToBigEndian(0x01020304u)[].dup;
    inInterpretDataFromBuffer(grande, valor);
    exigeIgual(valor, 0x01020304u, "inteiro big-endian");
}

/// inLoadPuppetFromMemory espera JSON, não os bytes INP (o nome sugere o contrário).
void carregarDaMemoriaEJson() {
    auto p = puppetDeTeste();
    auto r = inLoadPuppetFromMemory(cast(ubyte[]) inToJson(p));
    exigeIgual(r.parameters.length, 2, "JSON em memória carrega");
    bool falhou;
    try
        inLoadPuppetFromMemory(inWriteINPPuppetMemory(p));
    catch (Exception)
        falhou = true;
    exige(falhou, "bytes INP são recusados por inLoadPuppetFromMemory");
}

private string pastaTemporaria() {
    auto pasta = buildPath(tempDir, format("ivt-q02-%s", thisProcessID));
    mkdirRecurse(pasta);
    return pasta;
}

/// inWriteINPExtensions regrava só a seção EXT de um arquivo INP existente (o Creator usa ao salvar).
void extensoesEmArquivo() {
    auto pasta = pastaTemporaria();
    scope (exit)
        rmdirRecurse(pasta);
    auto comExt = buildPath(pasta, "com-ext.inp");
    auto p = puppetDeTeste();
    p.extData["com.inochivtuber.a"] = cast(ubyte[]) "1";
    inWriteINPPuppet(p, comExt);
    auto json = inToJson(inLoadPuppet(comExt));
    p.extData["com.inochivtuber.a"] = cast(ubyte[]) "22";
    p.extData["com.inochivtuber.b"] = cast(ubyte[]) "x";
    inWriteINPExtensions(p, comExt);
    auto r = inLoadPuppet(comExt);
    exigeIgual(r.extData.length, 2, "seção EXT substituída");
    exigeIgual(cast(string) r.extData["com.inochivtuber.a"], "22", "valor novo");
    exigeIgual(inToJson(r), json, "o resto do arquivo fica igual");
    p.extData = null;
    inWriteINPExtensions(p, comExt);
    exigeIgual(inLoadPuppet(comExt).extData.length, 0, "seção EXT vazia é removida");

    auto semExt = buildPath(pasta, "sem-ext.inx");
    auto q = puppetDeTeste();
    inWriteINPPuppet(q, semExt);
    q.extData["com.inochivtuber.c"] = cast(ubyte[]) "novo";
    inWriteINPExtensions(q, semExt);
    auto s = inLoadPuppet(semExt);
    exigeIgual(cast(string) s.extData["com.inochivtuber.c"], "novo", "seção EXT acrescentada");
    exigeIgual(s.parameters.length, 2, "modelo intacto após acrescentar");
}

void puppetEmArquivo() {
    auto pasta = pastaTemporaria();
    scope (exit)
        rmdirRecurse(pasta);
    auto p = puppetDeTeste();
    auto json = buildPath(pasta, "modelo.json");
    inWriteJSONPuppet(p, json);
    exigeIgual(inToJson(inLoadJSONPuppet(readText(json))), inToJson(p), "JSON em arquivo ida e volta");
    bool recusou;
    try
        inLoadPuppet(json);
    catch (Exception e)
        recusou = e.msg.canFind(".json");
    exige(recusou, "inLoadPuppet recusa extensão que não é .inp/.inx");
    auto falso = buildPath(pasta, "falso.inp");
    write(falso, "não é INP");
    recusou = false;
    try
        inLoadPuppet(falso);
    catch (Exception e)
        recusou = e.msg.canFind("Invalid data format");
    exige(recusou, "magia inválida recusada ao abrir arquivo");
}

Caso[] casos() {
    return [
        Caso("SER-01", "serializacao", "malha_ida_e_volta", Tipo.comportamento, false, &malhaIdaEVolta),
        Caso("SER-02", "serializacao", "transformacao_ida_e_volta", Tipo.comportamento, false, &transformacaoIdaEVolta),
        Caso("SER-03", "serializacao", "puppet_json_ida_e_volta", Tipo.comportamento, false, &puppetJsonIdaEVolta),
        Caso("SER-04", "serializacao", "puppet_inp_ida_e_volta", Tipo.comportamento, false, &puppetInpIdaEVolta),
        Caso("SER-05", "serializacao", "campos_desconhecidos_e_opcionais", Tipo.comportamento, false,
                &camposDesconhecidosEOpcionais),
        Caso("SER-06", "serializacao", "recusa_modo_sem_interpolacao", Tipo.comportamento, false, &recusaModoSemInterpolacao,
                "Q02-SER-MODO corrigido (ADR-007): Stepped/Bezier recusados no carregamento e no setter (ISO-01/02)"),
        Caso("SER-09", "serializacao", "recusa_tipo_de_no_desconhecido", Tipo.comportamento, false, &recusaTipoDeNoDesconhecido,
                "Q02-SER-TIPO corrigido (ADR-007): nó de tipo desconhecido é recusado com erro, em vez de sumir com a subárvore"),
        Caso("SER-07", "serializacao", "formato_binario", Tipo.comportamento, false, &formatoBinario),
        Caso("SER-08", "serializacao", "carregar_da_memoria_e_json", Tipo.comportamento, false, &carregarDaMemoriaEJson),
        Caso("SER-10", "serializacao", "extensoes_em_arquivo", Tipo.comportamento, false, &extensoesEmArquivo),
        Caso("SER-11", "serializacao", "puppet_em_arquivo", Tipo.comportamento, false, &puppetEmArquivo),
    ];
}
