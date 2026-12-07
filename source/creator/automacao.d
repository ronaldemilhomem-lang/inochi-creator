/*
    Copyright © 2026, InochiVTuber contributors
    Distributed under the 2-Clause BSD License, see LICENSE file.
    SPDX-License-Identifier: BSD-2-Clause

    A06: roteiro de automação de testes do editor. Compilado só nas configurações
    *-automacao do dub.sdl (version InAutomation); o .exe de referência (win32-full) não o
    contém. Sem a variável IVT_AUTOMACAO, nada acontece.

    O roteiro é um JSON {"saida": "relatorio.json", "passos": [...]}. Cada passo roda no laço
    principal do editor, entre quadros, chamando as mesmas funções que o menu usa:
      {"acao": "abrir", "arquivo": "..."}        incOpenProject
      {"acao": "salvar_como", "arquivo": "..."}  incSaveProject
      {"acao": "capturar", "arquivo": "..."}     inDumpViewport (RGBA cru da cena do Inochi2D)
      {"acao": "estado"}                         projeto ativo, nós, parâmetros e texturas
      {"acao": "esperar", "quadros": N}
      {"acao": "exportar_inp", "arquivo": "..."} incINPExport com as opções padrão da janela
                                                  de exportação (inclusive a escala forçada);
                                                  "atlas": N e "nao_linear": true mudam as opções
                                                  como o usuário faria na janela
      {"acao": "importar_inp", "arquivo": "..."} incImportINP (menu Arquivo > Importar > INP)
      {"acao": "parametro", "nome": "...", "valor": [x, y]}  ou  "valor": "neutro"
      {"acao": "automalha", "imagem": "...png", "processador": "contorno"|"grade", "saida": "...json"}
                                                  P04: cria uma Part com a imagem e roda o gerador
                                                  automático de malha do editor (configuração
                                                  padrão); grava vértices (pixels), índices e tempo
      {"acao": "deformar_caminho", "entrada": "...json", "saida": "...json"}
                                                  P05: deformação de caminho do editor (a mesma
                                                  CatmullSpline da ferramenta Path Deform). A
                                                  entrada tem vertices, indices, pontos_repouso e
                                                  pontos_pose; a saída, os vértices deformados, os
                                                  tempos de mapeamento e de pose e quantos vértices
                                                  o mapeamento ignorou (fora das pontas do caminho)
      {"acao": "avaliar_parametros", "entrada": "...json", "saida": "...json"}
                                                  P06: cria uma Part com a malha e parâmetros com
                                                  ligações de deformação (eixos, faixa, modo de
                                                  interpolação e o deslocamento de cada chave), põe
                                                  cada amostra de valores e chama Parameter.update(),
                                                  como o runtime; grava a soma dos deslocamentos
                                                  (Drawable.deformation) de cada amostra
    O relatório é regravado a cada passo, para sobrar evidência se o editor cair. Os diálogos
    abertos pelo editor (erro ao abrir, por exemplo) entram em cada passo.

    O tempo do Inochi2D avança 1/60 s por quadro (inSetTimingFunc, como a exportação de vídeo
    do editor), para que física e animação fiquem no mesmo estado no mesmo quadro em execuções
    diferentes; sem isso, duas capturas do mesmo arquivo já diferem.
*/
module creator.automacao;

version (InAutomation):

import creator;
import creator.core : incExit;
import creator.io.inpexport : IncINPExportSettings, IncINPPreviewInfo, incINPExport, incINPExportGenPreview;
import creator.viewport.common.automesh : AutoMeshProcessor, ContourAutoMeshProcessor, GridAutoMeshProcessor;
import creator.viewport.common.mesh : IncMesh;
import creator.viewport.common.spline : CatmullSpline, SplinePoint;
import creator.widgets.dialog : incDialogTextosAutomacao;
import inochi2d;
import std.datetime.stopwatch : AutoStart, StopWatch;
import std.file : readText, write;
import std.json;
import std.math : isFinite;
import std.process : environment;

private __gshared {
    JSONValue[] passos;
    JSONValue[] registros;
    string saida;
    size_t atual;
    int espera;
    bool ativo;
    bool terminou;
    StopWatch relogio;
    double tempo = 0;
}

/// Número JSON inteiro ou com fração.
private double numero(JSONValue v) {
    return v.type == JSONType.integer ? cast(double) v.integer
         : v.type == JSONType.uinteger ? cast(double) v.uinteger : v.floating;
}

/// Passo fixo de tempo do Inochi2D durante a automação.
enum PASSO_TEMPO = 1.0 / 60.0;

private double tempoFixo() {
    return tempo;
}

/// Quadros entre passos, para o editor desenhar o estado novo antes do passo seguinte.
enum QUADROS_ENTRE_PASSOS = 5;

void incAutomacaoIniciar() {
    string roteiro = environment.get("IVT_AUTOMACAO", null);
    if (roteiro is null) return;
    JSONValue doc = parseJSON(readText(roteiro));
    saida = doc["saida"].str;
    passos = doc["passos"].array;
    espera = cast(int) ("quadros_iniciais" in doc ? doc["quadros_iniciais"].integer : 30);
    relogio = StopWatch(AutoStart.yes);
    inSetTimingFunc(&tempoFixo);
    ativo = true;
    gravar();
}

/// Chamado uma vez por quadro, depois de incUpdate().
void incAutomacaoPasso() {
    if (!ativo || terminou) return;
    tempo += PASSO_TEMPO;
    if (espera > 0) {
        espera--;
        return;
    }
    if (atual >= passos.length) {
        terminou = true;
        gravar();
        incExit();
        return;
    }
    JSONValue passo = passos[atual++];
    JSONValue r = JSONValue(string[string].init);
    string acao = passo["acao"].str;
    r["acao"] = acao;
    r["indice"] = atual;
    r["t_ms"] = relogio.peek.total!"msecs";
    espera = QUADROS_ENTRE_PASSOS;
    auto tempo = StopWatch(AutoStart.yes);
    try {
        switch (acao) {
            case "abrir":
                r["arquivo"] = passo["arquivo"].str;
                r["ok"] = incOpenProject(passo["arquivo"].str);
                break;
            case "salvar_como":
                r["arquivo"] = passo["arquivo"].str;
                r["ok"] = incSaveProject(passo["arquivo"].str);
                break;
            case "capturar":
                int largura, altura;
                inGetViewport(largura, altura);
                ubyte[] dados = new ubyte[inViewportDataLength()];
                inDumpViewport(dados);
                write(passo["arquivo"].str, dados);
                r["arquivo"] = passo["arquivo"].str;
                r["largura"] = largura;
                r["altura"] = altura;
                r["ok"] = true;
                break;
            case "estado":
                Puppet p = incActivePuppet();
                r["projeto"] = incProjectPath();
                r["nos"] = contarNos(p.root);
                r["parametros"] = p.parameters.length;
                r["texturas"] = p.textureSlots.length;
                r["ok"] = true;
                break;
            case "esperar":
                espera = cast(int) passo["quadros"].integer;
                r["ok"] = true;
                break;
            case "exportar_inp":
                // Mesmo caminho do botão Export da janela: opções padrão e, se uma textura
                // não couber no atlas, a escala que a prévia calcula (ExportWindow.regenPreview).
                IncINPExportSettings opcoes;
                if ("atlas" in passo) opcoes.atlasResolution = cast(size_t) passo["atlas"].integer;
                if ("nao_linear" in passo) opcoes.nonLinearScaling = passo["nao_linear"].boolean;
                IncINPPreviewInfo previa = incINPExportGenPreview(incActivePuppet(), opcoes);
                if (previa.outputScale != 1) opcoes.scale = previa.outputScale;
                incINPExport(incActivePuppet(), opcoes, passo["arquivo"].str);
                r["arquivo"] = passo["arquivo"].str;
                r["escala"] = opcoes.scale;
                r["atlas"] = opcoes.atlasResolution;
                r["ok"] = true;
                break;
            case "importar_inp":
                size_t antes = incDialogTextosAutomacao().length;
                incImportINP(passo["arquivo"].str);
                r["arquivo"] = passo["arquivo"].str;
                r["ok"] = incDialogTextosAutomacao().length == antes;
                break;
            case "automalha":
                string imagem = passo["imagem"].str;
                string tipo = passo["processador"].str;
                r["imagem"] = imagem;
                r["processador"] = tipo;
                Texture textura = new Texture(ShallowTexture(imagem, 4));
                Part parte = inCreateSimplePart(textura, null, "p04");
                MeshData base = parte.getMesh();
                AutoMeshProcessor gerador;
                if (tipo == "grade") gerador = new GridAutoMeshProcessor();
                else gerador = new ContourAutoMeshProcessor();
                auto cronometro = StopWatch(AutoStart.yes);
                IncMesh resultado = gerador.autoMesh(parte, new IncMesh(base));
                double ms = cronometro.peek.total!"usecs" / 1000.0;
                MeshData dados = resultado.export_();
                // Vértices ficam centrados na imagem; o relatório usa pixels (origem no canto).
                JSONValue[] verts;
                foreach (v; dados.vertices)
                    verts ~= JSONValue([v.x + textura.width / 2.0, v.y + textura.height / 2.0]);
                JSONValue[] idx;
                foreach (i; dados.indices)
                    idx ~= JSONValue(cast(long) i);
                JSONValue malha = JSONValue(string[string].init);
                malha["imagem"] = imagem;
                malha["processador"] = tipo;
                malha["largura"] = textura.width;
                malha["altura"] = textura.height;
                malha["tempo_ms"] = ms;
                malha["vertices"] = JSONValue(verts);
                malha["indices"] = JSONValue(idx);
                write(passo["saida"].str, malha.toString());
                r["vertices"] = dados.vertices.length;
                r["triangulos"] = dados.indices.length / 3;
                r["tempo_ms"] = ms;
                r["ok"] = true;
                break;
            case "deformar_caminho":
                JSONValue entrada = parseJSON(readText(passo["entrada"].str));
                MeshData dados;
                foreach (v; entrada["vertices"].array) {
                    dados.vertices ~= vec2(cast(float) numero(v[0]), cast(float) numero(v[1]));
                    dados.uvs ~= dados.vertices[$ - 1];
                }
                foreach (i; entrada["indices"].array)
                    dados.indices ~= cast(ushort) i.integer;
                IncMesh malha = new IncMesh(dados);
                CatmullSpline caminho = new CatmullSpline;
                foreach (q; entrada["pontos_repouso"].array)
                    caminho.points ~= SplinePoint(vec2(cast(float) numero(q[0]), cast(float) numero(q[1])), 1, 1);
                caminho.update();
                // Como a ferramenta: o alvo nasce igual ao caminho e mapeia cada vértice no ponto
                // mais próximo da curva (deslocamento ao longo dela e distância na normal).
                auto mapear = StopWatch(AutoStart.yes);
                caminho.createTarget(malha, mat4.identity);
                double mapearMs = mapear.peek.total!"usecs" / 1000.0;
                size_t ignorados;
                foreach (rel; caminho.refOffsets)
                    if (!isFinite(rel.z)) ignorados++;
                foreach (k, q; entrada["pontos_pose"].array)
                    caminho.target.points[k].position = vec2(cast(float) numero(q[0]), cast(float) numero(q[1]));
                caminho.target.update();
                vec2[] semDeformacao = new vec2[malha.vertices.length];
                foreach (ref d; semDeformacao) d = vec2(0, 0);
                auto posar = StopWatch(AutoStart.yes);
                caminho.updateTarget(malha, null, mat4.identity, semDeformacao);
                double posarMs = posar.peek.total!"usecs" / 1000.0;
                JSONValue[] saidaVerts;
                foreach (v; malha.vertices)
                    saidaVerts ~= JSONValue([cast(double) v.position.x, cast(double) v.position.y]);
                JSONValue res = JSONValue(string[string].init);
                res["tempo_preparo_ms"] = mapearMs;
                res["tempo_pose_ms"] = posarMs;
                res["ignorados"] = ignorados;
                res["vertices"] = JSONValue(saidaVerts);
                write(passo["saida"].str, res.toString());
                r["vertices"] = malha.vertices.length;
                r["ignorados"] = ignorados;
                r["ok"] = true;
                break;
            case "avaliar_parametros":
                JSONValue entrada = parseJSON(readText(passo["entrada"].str));
                MeshData dados;
                foreach (v; entrada["vertices"].array) {
                    dados.vertices ~= vec2(cast(float) numero(v[0]), cast(float) numero(v[1]));
                    dados.uvs ~= dados.vertices[$ - 1];
                }
                foreach (i; entrada["indices"].array)
                    dados.indices ~= cast(ushort) i.integer;
                Part parte = new Part(dados, [], null);
                Parameter[] params;
                foreach (pj; entrada["parametros"].array) {
                    bool doisD = pj["vec2"].boolean;
                    Parameter param = new Parameter(pj["nome"].str, doisD);
                    param.min = vec2(cast(float) numero(pj["min"][0]), cast(float) numero(pj["min"][1]));
                    param.max = vec2(cast(float) numero(pj["max"][0]), cast(float) numero(pj["max"][1]));
                    foreach (eixo; 0 .. 2) {
                        float[] pontos;
                        foreach (x; pj["eixos"][eixo].array)
                            pontos ~= cast(float) numero(x);
                        param.axisPoints[eixo] = pontos;
                    }
                    auto ligacao = cast(DeformationParameterBinding) param.createBinding(parte, "deform", false);
                    ligacao.interpolateMode = pj["cubico"].boolean ? InterpolateMode.Cubic : InterpolateMode.Linear;
                    foreach (chave; pj["chaves"].array) {
                        vec2[] desloc;
                        foreach (d; chave["deslocamentos"].array)
                            desloc ~= vec2(cast(float) numero(d[0]), cast(float) numero(d[1]));
                        ligacao.update(vec2u(cast(uint) chave["x"].integer, cast(uint) chave["y"].integer), desloc);
                    }
                    param.addBinding(ligacao);
                    params ~= param;
                }
                JSONValue[] amostras;
                auto avaliar = StopWatch(AutoStart.yes);
                foreach (aj; entrada["amostras"].array) {
                    parte.deformStack.preUpdate();
                    foreach (k, param; params) {
                        param.value = vec2(cast(float) numero(aj[k][0]), cast(float) numero(aj[k][1]));
                        param.update();
                    }
                    JSONValue[] ds;
                    foreach (d; parte.deformation)
                        ds ~= JSONValue([cast(double) d.x, cast(double) d.y]);
                    amostras ~= JSONValue(ds);
                }
                JSONValue res = JSONValue(string[string].init);
                res["deformacoes"] = JSONValue(amostras);
                res["tempo_ms"] = avaliar.peek.total!"usecs" / 1000.0;
                write(passo["saida"].str, res.toString());
                r["amostras"] = amostras.length;
                r["ok"] = true;
                break;
            case "parametro":
                string nome = passo["nome"].str;
                r["nome"] = nome;
                r["ok"] = false;
                foreach (param; incActivePuppet().parameters) {
                    if (param.name != nome) continue;
                    if (passo["valor"].type == JSONType.string) {
                        param.value = param.defaults;
                    } else {
                        auto v = passo["valor"].array;
                        param.value = vec2(cast(float) v[0].get!double, cast(float) v[1].get!double);
                    }
                    r["valor"] = [param.value.x, param.value.y];
                    r["ok"] = true;
                    break;
                }
                break;
            default:
                r["ok"] = false;
                r["erro"] = "ação desconhecida";
        }
    } catch (Throwable t) {
        r["ok"] = false;
        r["excecao"] = t.msg;
    }
    r["duracao_ms"] = tempo.peek.total!"usecs" / 1000.0;
    r["dialogos"] = incDialogTextosAutomacao();
    registros ~= r;
    gravar();
}

private size_t contarNos(Node no) {
    size_t total = 1;
    foreach (filho; no.children)
        total += contarNos(filho);
    return total;
}

private void gravar() {
    JSONValue doc = JSONValue(string[string].init);
    doc["schema_version"] = 1;
    doc["concluido"] = terminou;
    doc["passos"] = JSONValue(registros);
    write(saida, doc.toPrettyString());
}
