/* SPDX-License-Identifier: BSD-2-Clause
   Q03: real SDK MeshData -> existing P03 ABI -> SDK serialization.
   Test-only pilot; no editor feature, new engine or production IPC protocol. */
module contratos;

import inochi2d;
import inmath;
import ivt.piloto;
import ivt.piloto.c : bindAll, unbindAll, anyBound, BindStatus;
import ivt.piloto.loader : NativeLibrary;
import quadro;
import core.memory : GC;
import std.algorithm : canFind;
import std.file : write;
import std.getopt : getopt;
import std.json;
import std.stdio : writefln;

private NativeLibrary good;
private string modulePath, variantV2, variantIncomplete;
private immutable float[6] matrix = [1, 0, 0, 1, 5, -2];

MeshData model() {
    MeshData m;
    m.vertices = [vec2(-2, -1), vec2(6, 0), vec2(0, 8)];
    m.uvs = [vec2(0, 0), vec2(1, 0), vec2(0, 1)];
    m.indices = [0, 1, 2];
    m.origin = vec2(2, 3);
    return m;
}

float[] xy(MeshData m) {
    float[] values;
    foreach (v; m.vertices) values ~= [v.x, v.y];
    return values;
}

void roundtrip() {
    auto m = model();
    const before = inToJson(m);
    auto input = xy(m);
    auto output = new float[input.length];
    auto pilot = Pilot.create();
    pilot.name = "Malha ação — Q03";
    exigeIgual(pilot.name, "Malha ação — Q03", "nome UTF-8 cruza a ABI");
    pilot.transform(input, matrix, output);
    exigeIgual(output, [3f, -3, 11, -2, 5, 6], "transformação da malha no módulo C++");
    auto changed = inLoadJsonDataFromMemory!MeshData(before);
    foreach (i; 0 .. changed.vertices.length)
        changed.vertices[i] = vec2(output[2 * i], output[2 * i + 1]);
    auto restored = inLoadJsonDataFromMemory!MeshData(inToJson(changed));
    exigeIgual(restored.vertices, changed.vertices, "vértices voltam pelo SDK");
    exigeIgual(restored.uvs, m.uvs, "UVs preservadas");
    exigeIgual(restored.indices, m.indices, "índices preservados");
    exigeIgual(restored.origin, m.origin, "origem preservada");
    exigeIgual(inToJson(m), before, "modelo fonte intacto");
}

void smallBuffer() {
    auto m = model(); const before = inToJson(m);
    auto pilot = Pilot.create(); auto input = xy(m);
    float[] output = [99, 98]; bool refused;
    try pilot.transform(input, matrix, output);
    catch (IvtError error) { refused = error.status == IVT_ERR_BUFFER_TOO_SMALL; }
    exige(refused, "capacidade insuficiente vira erro D depois da ABI");
    exigeIgual(output, [99f, 98], "sem escrita parcial");
    exigeIgual(inToJson(m), before, "modelo não alterado pela falha");
    roundtrip();
}

void nativeException() {
    auto m = model(); const before = inToJson(m);
    auto pilot = Pilot.create(); auto input = xy(m); auto output = new float[input.length];
    exigeIgual(ivt_piloto_debug_fail_next(pilot.raw(), IVT_PILOTO_FAIL_STD_EXCEPTION), IVT_OK, "injetar erro C++");
    bool refused;
    try pilot.transform(input, matrix, output);
    catch (IvtError error) { refused = error.status == IVT_ERR_INTERNAL; }
    exige(refused, "exceção C++ contida vira código e exceção D");
    exigeIgual(inToJson(m), before, "falha nativa não altera SDK");
    pilot.transform(input, matrix, output);
    exigeIgual(output[0], 3f, "mesmo handle funciona depois da falha");
}

void copiedBuffer() {
    auto m = model(); auto input = xy(m); float[] copied;
    {
        auto pilot = Pilot.create();
        copied = pilot.subdivide(input, 1);
        exigeIgual(ivt_piloto_debug_live_objects(), 1UL, "buffer nativo já liberado; só handle vivo");
    }
    exigeIgual(ivt_piloto_debug_live_objects(), 0UL, "handle nativo liberado");
    GC.collect(); GC.minimize();
    exigeIgual(copied.length, 12UL, "resultado D vive depois do handle e da coleta");
    MeshData changed;
    foreach (i; 0 .. copied.length / 2) changed.vertices ~= vec2(copied[2 * i], copied[2 * i + 1]);
    // Six-vertex convex fixture only; not a triangulation implementation.
    changed.indices = [0, 1, 2, 0, 2, 3, 0, 3, 4, 0, 4, 5];
    auto restored = inLoadJsonDataFromMemory!MeshData(inToJson(changed));
    exigeIgual(restored.vertices, changed.vertices, "buffer copiado integra e persiste no SDK");
}

void cancellation() {
    auto m = model(); const before = inToJson(m);
    auto pilot = Pilot.create(); bool cancelled;
    try pilot.subdivide(xy(m), 3, (ulong, ulong) => false);
    catch (IvtError error) { cancelled = error.status == IVT_ERR_CANCELLED; }
    exige(cancelled, "cancelamento atravessa o adaptador");
    exigeIgual(inToJson(m), before, "cancelamento não aplica resultado parcial");
    exigeIgual(ivt_piloto_debug_live_objects(), 1UL, "nenhum buffer nativo retido");
    auto input = xy(m); auto output = new float[input.length];
    pilot.transform(input, matrix, output);
    exigeIgual(output[0], 3f, "recuperação após cancelar");
}

void callbackFailure() {
    auto m = model(); const before = inToJson(m);
    auto pilot = Pilot.create(); bool caught;
    try pilot.subdivide(xy(m), 3, delegate bool(ulong, ulong) {
        GC.collect();
        throw new Exception("Q03 callback");
    });
    catch (Exception error) { caught = error.msg == "Q03 callback"; }
    exige(caught, "trampolim contém a exceção, devolve cancelar e relança só em D");
    exigeIgual(inToJson(m), before, "modelo retido durante GC e falha do callback");
    exigeIgual(ivt_piloto_debug_live_objects(), 1UL, "nenhum buffer nativo retido");
}

void missingModule() {
    auto m = model(); const before = inToJson(m);
    auto missing = NativeLibrary.openPath(modulePath ~ ".ausente");
    exige(!missing.loaded && missing.error.length > 0, "módulo ausente tem diagnóstico");
    scope (exit) missing.close();
    exigeIgual(inToJson(inLoadJsonDataFromMemory!MeshData(before)), before, "SDK permanece utilizável");
    roundtrip();
}

void rejectedVariant(string path, BindStatus expected) {
    auto m = model(); const before = inToJson(m);
    auto variant = NativeLibrary.openPath(path);
    exige(variant.loaded, "variante carregada para testar o contrato");
    scope (exit) {
        bindAll((const(char)* name) nothrow { return good.symbol(name); });
        variant.close();
    }
    auto result = bindAll((const(char)* name) nothrow { return variant.symbol(name); });
    exigeIgual(result.status, expected, "contrato incompatível recusado");
    exige(!anyBound(), "ponteiros inválidos nunca publicados");
    if (expected == BindStatus.missingSymbol)
        exige(result.missing.canFind("ivt_piloto_cancel"), "símbolo faltante identificado");
    exigeIgual(inToJson(m), before, "recusa não altera modelo");
}

void wrongVersion() { rejectedVariant(variantV2, BindStatus.versionMismatch); roundtrip(); }
void missingSymbol() { rejectedVariant(variantIncomplete, BindStatus.missingSymbol); roundtrip(); }

void oddTransformBuffers() {
    auto m = model(); const before = inToJson(m);
    auto pilot = Pilot.create();
    auto input = xy(m); auto output = new float[input.length];
    bool refused;
    try pilot.transform(input ~ 123f, matrix, output);
    catch (IvtError error) { refused = error.status == IVT_ERR_INVALID_ARGUMENT; }
    exige(refused, "entrada XY ímpar precisa ser recusada, sem truncar o último valor");
    refused = false;
    auto oddOutput = new float[input.length + 1];
    try pilot.transform(input, matrix, oddOutput);
    catch (IvtError error) { refused = error.status == IVT_ERR_INVALID_ARGUMENT; }
    exige(refused, "saída XY ímpar precisa ser recusada");
    exigeIgual(inToJson(m), before, "buffers inválidos não alteram o SDK");
    pilot.transform(input, matrix, output);
    exigeIgual(output[0], 3f, "handle funciona depois da recusa local");
}

void oddSubdivision() {
    auto m = model(); const before = inToJson(m);
    auto pilot = Pilot.create(); bool refused;
    try pilot.subdivide(xy(m) ~ 123f, 1);
    catch (IvtError error) { refused = error.status == IVT_ERR_INVALID_ARGUMENT; }
    exige(refused, "polígono XY ímpar precisa ser recusado antes da ABI");
    exigeIgual(ivt_piloto_debug_live_objects(), 1UL, "nenhum buffer retido");
    exigeIgual(inToJson(m), before, "polígono inválido não altera modelo");
    exigeIgual(pilot.subdivide(xy(m), 1).length, 12UL, "operação válida posterior funciona");
}

void nativePoseAsDeformation() {
    auto source = model();
    const before = inToJson(source);
    float[] output = new float[source.vertices.length * 2];
    {
        auto pilot = Pilot.create();
        const float[6] pose = [0, 1, -1, 0, 3, 2];
        pilot.transform(xy(source), pose, output);
    }
    GC.collect();
    exigeIgual(output, [4f, 0, 3, 8, -5, 2], "pose nativa sobrevive à liberação do handle");
    vec2[] offsets;
    foreach (i, vertex; source.vertices)
        offsets ~= vec2(output[2 * i], output[2 * i + 1]) - vertex;
    auto deformation = inLoadJsonDataFromMemory!Deformation(inToJson(Deformation(offsets)));
    exigeIgual(deformation.vertexOffsets[0], vec2(6, 1), "offset do primeiro vértice");
    exigeIgual(deformation.vertexOffsets[1], vec2(-3, 8), "offset do segundo vértice");
    exigeIgual(deformation.vertexOffsets[2], vec2(-5, -6), "offset do terceiro vértice");
    auto half = deformation * 0.5f;
    auto preview = inLoadJsonDataFromMemory!MeshData(before);
    foreach (i; 0 .. preview.vertices.length)
        preview.vertices[i] += half.vertexOffsets[i];
    auto restored = inLoadJsonDataFromMemory!MeshData(inToJson(preview));
    exigeIgual(restored.vertices, [vec2(1, -0.5), vec2(4.5, 4), vec2(-2.5, 5)],
        "meia pose combina deslocamentos, sem substituir a geometria base");
    exigeIgual(restored.uvs, source.uvs, "deformação preserva UVs");
    exigeIgual(restored.indices, source.indices, "deformação preserva topologia");
    exigeIgual(restored.origin, source.origin, "deformação preserva origem");
    exigeIgual(inToJson(source), before, "pose base não é alterada");
}

void nativeValuesAsParameter() {
    // As in Q02's headless host, register only the SDK contracts used here.
    // Full inInit() requires an OpenGL context and belongs to A06/Q04.
    import fghj : deserializeValue;
    inRegisterNodeType!Node;
    inParameterSetFactory((data) {
        auto parameter = new Parameter;
        data.deserializeValue(parameter);
        return parameter;
    });
    float[] output = new float[6];
    {
        auto pilot = Pilot.create();
        const float[6] pose = [0, 1, -1, 0, 3, 2];
        pilot.transform(xy(model()), pose, output);
    }
    auto puppet = new Puppet();
    auto target = new Node(puppet.root);
    target.name = "Q03 — vínculo nativo";
    auto parameter = new Parameter("Q03 — posições", false);
    parameter.min = vec2(0, 0);
    parameter.max = vec2(1, 1);
    parameter.insertAxisPoint(0, 0.5);
    auto bx = cast(ValueParameterBinding) parameter.getOrAddBinding(target, "transform.t.x");
    auto by = cast(ValueParameterBinding) parameter.getOrAddBinding(target, "transform.t.y");
    foreach (uint i; 0 .. 3) {
        bx.setValue(vec2u(i, 0), output[2 * i]);
        by.setValue(vec2u(i, 0), output[2 * i + 1]);
    }
    puppet.parameters ~= parameter;
    puppet.rescanNodes();
    const before = inToJson(puppet);
    auto restored = inLoadJSONPuppet(before);
    GC.collect();
    auto restoredTarget = restored.find!Node(target.uuid);
    auto restoredParameter = restored.findParameter(parameter.uuid);
    exige(restoredTarget !is null && restoredParameter !is null, "nó e parâmetro recuperados por UUID");
    exigeIgual(restoredParameter.bindings.length, 2UL, "dois vínculos persistidos");
    foreach (binding; restoredParameter.bindings)
        exige(binding.getNode() is restoredTarget, "vínculo resolve o nó recarregado, sem referência ao original");
    const float[2] positions = [0.25, 0.75];
    const vec2[2] expected = [vec2(3.5, 4), vec2(-1, 5)];
    foreach (i, position; positions) {
        restoredTarget.beginUpdate();
        restoredParameter.value = vec2(position, 0);
        restoredParameter.update();
        exigePerto(restoredTarget.getValue("transform.t.x"), expected[i].x, 1e-6, "interpolação X após recarregar");
        exigePerto(restoredTarget.getValue("transform.t.y"), expected[i].y, 1e-6, "interpolação Y após recarregar");
    }
    exigeIgual(inToJson(puppet), before, "avaliação recarregada não altera o puppet original");
}

void overflowLeavesCallerBuffer() {
    auto pilot = Pilot.create();
    float[6] input = [0, 0, 2, 0, 0, 2];
    const float[6][2] extremes = [[float.max, 0, 0, 1, 0, 0], [1, 0, 0, float.max, 0, 0]];
    float[6] output;
    foreach (ref extreme; extremes) {
        output[] = [99f, 98, 97, 96, 95, 94];
        const expected = output;
        const status = ivt_piloto_transform(pilot.raw(), input.ptr, 3, extreme.ptr, output.ptr, 3);
        exigeIgual(status, IVT_ERR_LIMIT_EXCEEDED, "resultado infinito X ou Y deve ser recusado pela ABI");
        exigeIgual(output, expected, "nem o primeiro vértice válido pode ser escrito antes da recusa");
        exige(lastErrorMessage().length > 0, "limite numérico tem diagnóstico");
    }
    pilot.transform(input[], matrix, output[]);
    exigeIgual(output[], [5f, -2, 7, -2, 5, 0], "mesmo handle recupera após overflow");
    exigeIgual(lastErrorMessage(), "", "sucesso posterior limpa o erro numérico");
}

void overflowLeavesInPlaceInput() {
    auto pilot = Pilot.create();
    float[6] input = [0, 0, 2, 0, 0, 2];
    const before = input;
    const float[6] extreme = [-float.max, 0, 0, 1, 0, 0];
    bool refused;
    try pilot.transform(input[], extreme, input[]);
    catch (IvtError error) { refused = error.status == IVT_ERR_LIMIT_EXCEEDED; }
    exige(refused, "overflow negativo retorna exceção D após sair do módulo C++");
    exigeIgual(input, before, "transformação no lugar preserva a entrada inteira ao falhar");
    pilot.transform(input[], matrix, input[]);
    exigeIgual(input[], [5f, -2, 7, -2, 5, 0], "transformação no lugar recupera após recusa");
}

void finiteFloatBoundaryRoundtrip() {
    auto source = model();
    source.vertices = [vec2(float.max, 0), vec2(-float.max, 0), vec2(0, 2)];
    const before = inToJson(source);
    auto pilot = Pilot.create();
    auto input = xy(source);
    auto output = new float[input.length];
    const float[6] half = [0.5, 0, 0, 0.5, 0, 0];
    pilot.transform(input, half, output);
    exigeIgual(output, [float.max * 0.5f, 0f, -float.max * 0.5f, 0f, 0f, 1f],
        "valores extremos finitos continuam aceitos sem clamp");
    auto changed = inLoadJsonDataFromMemory!MeshData(before);
    foreach (i; 0 .. changed.vertices.length)
        changed.vertices[i] = vec2(output[2 * i], output[2 * i + 1]);
    auto restored = inLoadJsonDataFromMemory!MeshData(inToJson(changed));
    exigeIgual(restored.vertices, changed.vertices, "limite finito sobrevive ao JSON do SDK");
    exigeIgual(restored.uvs, source.uvs, "UVs preservadas no limite finito");
    exigeIgual(restored.indices, source.indices, "índices preservados no limite finito");
    exigeIgual(inToJson(source), before, "modelo base extremo preservado");
}

int main(string[] args) {
    string reportPath;
    getopt(args, "module", &modulePath, "v2", &variantV2, "incomplete", &variantIncomplete, "report", &reportPath);
    good = NativeLibrary.openPath(modulePath);
    exige(good.loaded, "módulo piloto disponível: " ~ good.error);
    scope (exit) { unbindAll(); good.close(); }
    exigeIgual(bindAll((const(char)* name) nothrow { return good.symbol(name); }).status, BindStatus.ok, "ABI carregada");
    Caso[] cases = [
        Caso("IN01", "integracao", "sdk_abi_json", Tipo.comportamento, false, &roundtrip),
        Caso("IN02", "integracao", "buffer_falha_recupera", Tipo.comportamento, false, &smallBuffer),
        Caso("IN03", "integracao", "excecao_cpp_recupera", Tipo.comportamento, false, &nativeException),
        Caso("IN04", "integracao", "ownership_gc_serializacao", Tipo.comportamento, false, &copiedBuffer),
        Caso("IN05", "integracao", "cancelamento_sem_aplicar", Tipo.comportamento, false, &cancellation),
        Caso("IN06", "integracao", "callback_falha_gc", Tipo.comportamento, false, &callbackFailure),
        Caso("IN07", "integracao", "modulo_ausente_preserva_sdk", Tipo.comportamento, false, &missingModule),
        Caso("IN08", "integracao", "abi_incompativel_recupera", Tipo.comportamento, false, &wrongVersion),
        Caso("IN09", "integracao", "simbolo_ausente_recupera", Tipo.comportamento, false, &missingSymbol),
        Caso("IN10", "integracao", "xy_impar_transformacao", Tipo.comportamento, false, &oddTransformBuffers),
        Caso("IN11", "integracao", "xy_impar_subdivisao", Tipo.comportamento, false, &oddSubdivision),
        Caso("IN12", "integracao", "pose_nativa_deformacao_sdk", Tipo.comportamento, false, &nativePoseAsDeformation),
        Caso("IN13", "integracao", "valores_nativos_parametro_recarregado", Tipo.comportamento, false, &nativeValuesAsParameter),
        Caso("IN14", "integracao", "overflow_preserva_buffer", Tipo.comportamento, false, &overflowLeavesCallerBuffer),
        Caso("IN15", "integracao", "overflow_preserva_entrada_no_lugar", Tipo.comportamento, false, &overflowLeavesInPlaceInput),
        Caso("IN16", "integracao", "limite_float_finito_json", Tipo.comportamento, false, &finiteFloatBoundaryRoundtrip)
    ];
    JSONValue[] rows; size_t failed;
    foreach (test; cases) {
        auto result = executa(test);
        auto live = ivt_piloto_debug_live_objects();
        if (live != 0) { result.aprovado = false; result.detalhe ~= "; objetos nativos retidos"; }
        failed += !result.aprovado;
        rows ~= JSONValue(["id": JSONValue(result.id), "name": JSONValue(result.nome),
            "passed": JSONValue(result.aprovado), "detail": JSONValue(result.detalhe),
            "ms": JSONValue(result.ms), "native_live_after": JSONValue(live)]);
        writefln("%s %s %s %s", result.id, result.nome, result.aprovado ? "aprovado" : "REPROVADO", result.detalhe);
    }
    JSONValue report = JSONValue(["stage": JSONValue("Q03"), "cases": JSONValue(rows),
        "passed": JSONValue(cases.length - failed), "failed": JSONValue(failed),
        "scope": JSONValue("SDK MeshData / Deformation / Parameter / P03 ABI / JSON; no production IPC or Session runtime"),
        "result": JSONValue(failed ? "reprovado" : "aprovado")]);
    if (reportPath.length) write(reportPath, report.toPrettyString ~ "\n");
    return failed ? 1 : 0;
}
