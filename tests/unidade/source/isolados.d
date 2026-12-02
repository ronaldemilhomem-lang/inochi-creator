/*
    Copyright © 2026, InochiVTuber contributors
    Distributed under the 2-Clause BSD License, see LICENSE file.
    SPDX-License-Identifier: BSD-2-Clause

    Q02 — casos que podem derrubar o processo. Cada um roda num processo filho
    (--caso-isolado ID). O pai classifica o desfecho e o compara com o desfecho
    registrado (caracterização): "concluiu", "recusou" (exceção tratada) ou "derrubou"
    (sinal no Linux, código NTSTATUS de falha no Windows).
*/
module isolados;

import inochi2d;
import inmath;
import quadro;
import std.array : replace;
import std.conv : to;
import std.file : exists, read;
import std.format : format;
import std.path : buildPath;
import std.stdio : stdout, writeln;
import std.string : strip;

struct Isolado {
    string id;
    string area;
    string nome;
    Tipo tipo;
    bool precisaGl;
    bool precisaCorpus;
    string esperado; // concluiu | recusou | derrubou, ou alternativas separadas por "|"
    string observacao;
    void function(string corpus) corpo;
}

private void relata(string texto) {
    writeln("ISOLADO=", texto);
    stdout.flush();
}

private Puppet puppetComModo(string modo) {
    static import serializacao;

    auto json = inToJson(serializacao.puppetDeTeste())
        .replace("\"interpolate_mode\":\"Cubic\"", "\"interpolate_mode\":\"" ~ modo ~ "\"");
    return inLoadJSONPuppet(json);
}

void aplicaModo(string modo) {
    auto p = puppetComModo(modo);
    relata("carregado com " ~ modo);
    p.parameters[0].value = vec2(0.3, 0.3);
    p.parameters[0].update();
    relata("aplicado sem falha");
}

Isolado[] casos() {
    return [
        Isolado("ISO-01", "parametros", "aplicar_modo_stepped", Tipo.comportamento, false, false, "recusou",
            "Q02-SER-MODO corrigido (ADR-007): Stepped é recusado ao carregar; antes caía em assert(0) ao aplicar",
            (string) { aplicaModo("Stepped"); }),
        Isolado("ISO-02", "parametros", "aplicar_modo_bezier", Tipo.comportamento, false, false, "recusou",
            "Q02-SER-MODO corrigido (ADR-007): Bezier é recusado ao carregar; antes caía em assert(0) ao aplicar",
            (string) { aplicaModo("Bezier"); }),
        Isolado("ISO-03", "geometria", "create_quad_mesh", Tipo.achado, false, false, "derrubou",
            "Q02-GEO-QUAD: createQuadMesh escreve em gridAxes vazio (sem uso no Creator)",
            (string) {
                auto m = MeshData.createQuadMesh(vec2i(100, 100), vec4(0, 0, 1, 1), vec2i(2, 2));
                relata(format("criou %s vértices", m.vertices.length));
            }),
        Isolado("ISO-04", "parametros", "mover_ponto_de_eixo", Tipo.achado, false, false, "concluiu",
            "Q02-PAR-MOVER: moveAxisPoint lê o eixo inteiro em vez do ponto e não grava o novo valor (sem uso no Creator)",
            (string) {
                auto p = new Parameter("x", false);
                p.axisPoints[0] = [0f, 0.3, 0.6, 1];
                p.moveAxisPoint(0, 1, 0.8);
                relata(format("eixo após mover o ponto 1 para 0,8: %s", p.axisPoints[0]));
            }),
        Isolado("ISO-05", "serializacao", "vertices_impares", Tipo.comportamento, false, false, "recusou",
            "lista de vértices com quantidade ímpar de números",
            (string) {
                auto m = inLoadJsonDataFromMemory!MeshData("{\"verts\":[0,0,1,0,0],\"indices\":[0,1,2]}");
                relata(format("carregou %s vértices: %s", m.vertices.length, m.vertices));
            }),
        Isolado("ISO-06", "parametros", "deformacao_contagem_errada", Tipo.achado, true, false, "concluiu|derrubou",
            "Q02-PAR-CONTAGEM: deformação com contagem errada de vértices não é recusada; a interpolação lê além do vetor",
            (string) {
                import com_gl : parteDeTeste;

                auto parte = parteDeTeste();
                auto p = new Parameter("sorriso", false);
                auto b = cast(DeformationParameterBinding) p.getOrAddBinding(parte, "deform");
                b.update(vec2u(1, 0), [vec2(1, 1)]); // 1 deslocamento para 4 vértices
                relata("update aceito");
                p.value = vec2(0.5, 0);
                parte.beginUpdate();
                p.update();
                parte.update();
                relata(format("aplicado sem exceção: %s deslocamentos", parte.deformation.length));
            }),
    ] ~ casosDoCorpus();
}

/// As 7 entradas inválidas do corpus Q01 (PR #2) lidas pelo leitor INP do SDK. As quatro
/// primeiras falham antes das texturas e rodam também sem OpenGL.
private Isolado[] casosDoCorpus() {
    struct Entrada {
        string nome;
        string esperado;
        Tipo tipo;
        bool precisaGl;
        string nota;
    }

    enum limites = "Q02-SER-LIMITES corrigido (ADR-007): tamanho declarado além do fim do arquivo é recusado";
    enum valida = "Q02-SER-VALIDA: o SDK não valida índices de malha nem referências de textura";
    Entrada[] entradas = [
        Entrada("invalid-empty", "recusou", Tipo.comportamento, false, ""),
        Entrada("invalid-magic", "recusou", Tipo.comportamento, false, ""),
        Entrada("invalid-json-length", "recusou", Tipo.comportamento, false, limites ~ " (antes derrubava)"),
        Entrada("invalid-json", "recusou", Tipo.comportamento, false, ""),
        Entrada("invalid-texture-truncated", "recusou", Tipo.comportamento, true, limites ~ " (antes lia além do fim)"),
        Entrada("invalid-mesh-index", "concluiu", Tipo.achado, true, valida),
        Entrada("invalid-texture-reference", "concluiu", Tipo.achado, true, valida),
    ];
    Isolado[] lista;
    foreach (i, e; entradas)
        lista ~= Isolado(format("ISO-%02d", 7 + i), "serializacao", "inp_" ~ e.nome.replace("-", "_"), e.tipo,
            e.precisaGl, true, e.esperado, (e.nota.length ? e.nota ~ " | " : "") ~ "corpus Q01: " ~ e.nome ~ ".inx", null);
    return lista;
}

/// Executado no processo filho.
int executaFilho(string id, string corpus) {
    foreach (c; casos()) {
        if (c.id != id)
            continue;
        try {
            if (c.precisaCorpus) {
                import std.string : indexOf;

                auto nome = c.observacao[c.observacao.indexOf("corpus Q01: ") + "corpus Q01: ".length .. $];
                auto bytes = cast(ubyte[]) read(buildPath(corpus, nome));
                auto p = inLoadINPPuppet(bytes);
                relata(format("aceito: %s nós de topo, %s texturas", p.root.children.length, p.textureSlots.length));
            } else
                c.corpo(corpus);
        } catch (Exception e) {
            relata("exceção: " ~ e.msg);
            return 3;
        }
        return 0;
    }
    relata("caso desconhecido " ~ id);
    return 2;
}

/// Classifica o código de saída do processo filho.
string classifica(int status) {
    version (Windows) {
        // Códigos NTSTATUS de falha (0xC...) chegam como inteiro negativo.
        if (status < 0 || cast(uint) status >= 0xC0000000)
            return "derrubou";
    } else {
        if (status < 0)
            return "derrubou";
    }
    if (status == 0)
        return "concluiu";
    if (status == 3)
        return "recusou";
    return "derrubou";
}
