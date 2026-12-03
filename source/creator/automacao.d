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
import creator.widgets.dialog : incDialogTextosAutomacao;
import inochi2d;
import std.datetime.stopwatch : AutoStart, StopWatch;
import std.file : readText, write;
import std.json;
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
