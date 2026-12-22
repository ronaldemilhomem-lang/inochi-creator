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
      {"acao": "salvar_e_editar", "arquivo": "..."}  incSaveStart (menu Salvar, sem esperar) e, com
                                                  a gravação em andamento, muda nomes e uma textura
      {"acao": "conferir_salvo", "arquivo": "..."}  espera a gravação; o arquivo tem de ter os mesmos
                                                  bytes que inWriteINPPuppetMemory antes da edição
      {"acao": "copia_automatica"}               incAutosaveProject do projeto aberto
      {"acao": "restaurar_copia", "arquivo": "..."}  incRestoreAutosave (botão Restaurar)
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
      {"acao": "animacao_original", "entrada": "...json", "saida": "...json"}
                                                  P07: o tempo do Inochi2D sem a interface. Para
                                                  cada FPS, cria uma Animation como a janela do
                                                  editor (timestep = 1.0/fps) e toca com o
                                                  AnimationPlayer em várias taxas de atualização,
                                                  comparando hframe/frame com o tempo exato; e
                                                  serializa e lê de volta uma animação com chaves
      {"acao": "linha_do_tempo", "trilhas": T, "quadros": L, "fps": F, "chaves_por_trilha": K}
                                                  P07: cria T parâmetros e uma animação de L quadros
                                                  com uma trilha por parâmetro, abre no modo
                                                  Animação com o painel Timeline visível
      {"acao": "medir", "quadros": N}             P07: nos N quadros seguintes, tempo de cada quadro
                                                  e vértices e índices desenhados pelo ImGui
      {"acao": "sequenciador", "abrir": bool, "original": bool}
                                                  P07: o protótipo do sequenciador
                                                  (tools/p07/ivt_sequenciador.d) num painel
                                                  próprio, sobre a animação atual; "original"
                                                  mostra ou esconde o painel Timeline do editor
      {"acao": "sequenciador_entrada", "eventos": [...]}
                                                  P07: um evento por quadro, entregue ao protótipo
                                                  (x/y no widget, ou "chave": [trilha, índice] e
                                                  "dx"; botao, shift, ctrl, alt, roda, apagar)
      {"acao": "sequenciador_estado"}             P07: seleção, zoom, primitivas do último quadro e
                                                  os quadros das chaves (até 8 trilhas)
      {"acao": "sequenciador_aplicar"}            P07: grava as chaves de volta na animação atual,
                                                  arredondadas ao quadro
      {"acao": "animacao_estado", "nome": "..."}  P07: timestep, duração e quadros das chaves de uma
                                                  animação do projeto aberto
      {"acao": "curvas_original", "entrada": "...json", "saida": "...json"}
                                                  P08: AnimationLane.get do Inochi2D nos casos dados
                                                  (modo, chaves, amostras, "travar no FPS"), em bits
                                                  do float, para conferir a réplica
                                                  (tools/p08/ivt_curvas.d)
      {"acao": "curvas_animacao", "nome": "...", "fps": F, "quadros": L, "trilhas": [{"modo": "...", "chaves": [[q, v, τ]...]}]}
                                                  P08: cria parâmetros e uma animação com essas
                                                  trilhas (ou "gerar": {"trilhas", "chaves",
                                                  "passo", "modo"}) e a abre no modo Animação
      {"acao": "curvas", "abrir": bool, "original": bool, "conferir": bool}
                                                  P08: converte as trilhas da animação atual para o
                                                  protótipo de curvas, confere a conversão contra o
                                                  player do Inochi2D e abre o painel do protótipo
      {"acao": "curvas_entrada", "eventos": [...]}
                                                  P08: um evento por quadro para o protótipo ("chave":
                                                  [curva, índice], "alca": [curva, índice, "saida"],
                                                  "q" ou x, "v", "yf" ou y, ou "ancora" (relativo
                                                  à última chave ou alça referida); "dx", "dq"
                                                  (quadros) e "dy"; botao, shift, ctrl,
                                                  alt, roda, apagar; e os comandos desfazer, refazer,
                                                  interp, modo, enquadrar)
      {"acao": "curvas_estado"}                   P08: seleção, vista, primitivas, pilhas de desfazer e
                                                  as chaves (até 4 curvas e 64 chaves cada)
      {"acao": "fisica_original", "entrada": "...json", "saida": "...json"}
                                                  P09: SimplePhysics do Inochi2D num boneco de teste,
                                                  com o tempo de cada quadro e a posição da âncora
                                                  dados pelo roteiro; grava a saída do pêndulo e o
                                                  valor do parâmetro em bits do float, para conferir
                                                  a réplica (tools/p09/ivt_fisica.d)
      {"acao": "ref3d", "modelo": "...glb", "largura": L, "altura": A}
                                                  P10: lê o glTF (tools/p10/ivt_gltf.d) e cria o
                                                  render offscreen no contexto do editor
      {"acao": "ref3d_projecao", "casos": [{"angulos": [x, y, z], "perspectiva": bool}], "cores": [[r, g, b]...], "saida": "...json", "salvar": {"0": "...rgba"}}
                                                  P10: renderiza cada caso, lê os pixels e mede
                                                  quantidade e centroide de cada cor (marcos)
      {"acao": "ref3d_conflito", "casos": [[x, y, z]...], "controle": bool}
                                                  P10: viewport do Inochi2D antes e depois do
                                                  render 3D (pixels e estado do OpenGL iguais);
                                                  "controle" deixa polígonos em linhas de propósito
                                                  (prova que a comparação pega estado vazado)
      {"acao": "ref3d_ciclos", "n": N, "largura": L, "altura": A, "programa_proprio": bool}
                                                  P10: cria, renderiza, redimensiona e apaga N vezes;
                                                  objetos do OpenGL que sobraram e memória (com
                                                  "programa_proprio", cada um compila o seu shader)
      {"acao": "ref3d_fim"}                       P10: apaga a referência 3D (e o programa comum)
      {"acao": "ref3d_painel", "abrir": bool, "angulos": [x, y, z], "perspectiva": bool}
                                                  P10: painel com a imagem 3D renderizada a cada
                                                  quadro
      {"acao": "medir", "quadros": N, "janela": "..."}
                                                  com "janela", traz essa janela para a frente em vez
                                                  do painel Timeline
      {"acao": "spout", "dll": "...ivt_spout.dll", "nome": "...", "largura": L, "altura": A, "cpu": bool}
                                                  P15 (Windows): liga a saída Spout2 (tools/p15/ivt_spout.d);
                                                  a cada quadro desenha o boneco com fundo
                                                  transparente e manda; largura/altura 0 = viewport
      {"acao": "spout_congelar", "arquivo": "...rgba", "largura": L, "altura": A}
                                                  P15: desenha uma vez nesse tamanho, grava o que
                                                  mandou (RGBA de cima para baixo) e passa a
                                                  reenviar só essa imagem
      {"acao": "spout_estado"}                    P15: estado do OpenGL antes e depois de um
                                                  desenho da saída (nada pode mudar)
      {"acao": "spout_fase", "nome": "..."}       P15: marca o começo de uma fase nos tempos
      {"acao": "spout_fim"}                       P15: desliga e grava tempos por fase e o modo
      {"acao": "cair_teste"}                      Q13: chama um ponteiro de função nulo (confere falha.txt)
      {"acao": "esperar_s", "segundos": S}       P15: espera por tempo de relógio (para sessões longas,
                                                  em que a taxa de quadros do PC não é conhecida)
      {"acao": "mover", "ligar": bool, "hz": F}  P19: a cada quadro, põe todos os parâmetros do boneco
                                                  numa senoide própria (0,5×F a 1,5×F Hz, fase
                                                  diferente por eixo), como o rastreamento faria;
                                                  ligar false devolve os valores padrão
      {"acao": "janela", "estado": "minimizar"|"restaurar"}
                                                  P15: minimiza ou devolve a janela do editor
      {"acao": "historico"}                       B05: ações na pilha de desfazer e a posição atual
      {"acao": "desfazer"} / {"acao": "refazer"}  B05: o mesmo que Ctrl+Z e Ctrl+Shift+Z
      {"acao": "selecionar", "no": "..."}         B05: seleciona o nó pelo nome (sem "no", nenhum)
      {"acao": "editar", "edicao": "...", "no": "...", ...}
                                                  B05: uma edição com histórico, pelas mesmas funções
                                                  dos painéis: renomear, mistura, textura, propagar,
                                                  visivel, centralizar, duplicar, mesclar_psd,
                                                  mesclar_kra, premultiplicar, sangrar, reparo, ids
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
import creator.core.actionstack : incActionCanRedo, incActionCanUndo, incActionHistory, incActionIndex, incActionPush, incActionRedo, incActionUndo;
import creator.io.inpexport : IncINPExportSettings, IncINPPreviewInfo, incINPExport, incINPExportGenPreview;
import creator.viewport.common.automesh : AutoMeshProcessor, ContourAutoMeshProcessor, GridAutoMeshProcessor;
import creator.viewport.common.mesh : IncMesh;
import creator.viewport.common.spline : CatmullSpline, SplinePoint;
import creator.io.autosave : incAutosaveProject, incRestoreAutosave;
import creator.widgets.dialog : incDialogTextosAutomacao;
import inochi2d;
import inochi2d.core.animation.player : AnimationPlayer;
import creator.panels : incPanels, incAddPanel, Panel;
import ivt_sequenciador;
import ivt_curvas;
import ivt_gltf : lerGltf, Cena;
import ivt_proj : Camera, cabeca;
import ivt_render3d;
version (Windows) import ivt_spout;
version (Windows) import ivt_serie : Serie;
version (Windows) import ivt_falha : instalarFalha;
import bindbc.imgui;
import bindbc.opengl;
import core.thread : Thread;
import core.time : MonoTime, msecs;
import std.datetime.stopwatch : AutoStart, StopWatch;
import std.file : FileException, read, readText, write;
import std.json;
import std.math : abs, isFinite;
import std.algorithm : min, max;
import std.process : environment;

private __gshared {
    JSONValue[] passos;
    JSONValue[] registros;
    string saida;
    size_t atual;
    int espera;
    int quadrosSalvando;     // quadros da janela com uma gravação em andamento
    ubyte[] salvoEsperado;
    bool ativo;
    bool terminou;
    StopWatch relogio;
    double tempo = 0;
    // medir (P07)
    int medindo;
    size_t medIndice;
    MonoTime medUltimo;
    double[] medTempos;
    long[] medVertices, medIndices;
    // sequenciador (P07)
    Sequenciador seqProto;
    PainelSequenciador seqPainel;
    JSONValue[] seqFila;
    string medJanela = "Timeline###Timeline";
    // referência 3D (P10)
    Ref3D r3d;
    Cena r3dCena;
    PainelRef3D r3dPainel;
    double[3] r3dAngulos = [0, 0, 0];
    Camera r3dCamera;
    double[] r3dTempos;
    // curvas (P08)
    EditorCurvas curProto;
    PainelCurvas curPainel;
    JSONValue[] curFila;
    float curAltura = 380;
    float curAncX = 0, curAncY = 0; // posição da última chave ou alça referida, para arrastes
    EntradaQuadro curUltima;          // repetida (sem roda nem apagar) enquanto a fila está vazia
    double[] curTempos;               // ms de cada quadro do protótipo
    // saída Spout2 (P15)
    version (Windows) SaidaSpout spSaida;
    bool spCongelado;
    MonoTime prazo;                   // esperar_s (P15)
    bool comPrazo;
    // movimento dos parâmetros (P19)
    bool movendo;
    MonoTime moverInicio;
    double moverHz = 0.5;
    ulong moverQuadros;
}

/// P07: desenha as primitivas do protótipo com o ImDrawList da janela.
private final class PincelImGui : Pincel {
    ImDrawList* dl;
    ImVec2 o;
    void linha(float x0, float y0, float x1, float y1, uint cor) {
        ImDrawList_AddLine(dl, ImVec2(o.x + x0, o.y + y0), ImVec2(o.x + x1, o.y + y1), cor, 1);
    }
    void losango(float cx, float cy, float r, uint cor, bool selecionado) {
        auto a = ImVec2(o.x + cx, o.y + cy - r), b = ImVec2(o.x + cx + r, o.y + cy), c = ImVec2(o.x + cx, o.y + cy + r),
             d = ImVec2(o.x + cx - r, o.y + cy);
        ImDrawList_AddQuadFilled(dl, a, b, c, d, cor);
        if (selecionado) ImDrawList_AddQuad(dl, a, b, c, d, 0xFFFFFFFF, 2);
    }
    void retangulo(float x0, float y0, float x1, float y1, uint cor, bool cheio) {
        if (cheio) ImDrawList_AddRectFilled(dl, ImVec2(o.x + x0, o.y + y0), ImVec2(o.x + x1, o.y + y1), cor);
        else ImDrawList_AddRect(dl, ImVec2(o.x + x0, o.y + y0), ImVec2(o.x + x1, o.y + y1), cor);
    }
}

/// P07: painel do protótipo; a entrada vem da fila do roteiro, um evento por quadro.
private final class PainelSequenciador : Panel {
    PincelImGui pincel;
    this() {
        super("SequenciadorIVT", "Sequenciador IVT", false);
        pincel = new PincelImGui;
    }
    override void onBeginUpdate() {
        // Tamanho fixo para as medidas: a largura do painel Timeline na disposição padrão
        // (1174 px) e altura para 8 trilhas.
        igSetNextWindowPos(ImVec2(40, 120), ImGuiCond.Always);
        igSetNextWindowSize(ImVec2(1190, 260), ImGuiCond.Always);
        super.onBeginUpdate();
    }
    override void onUpdate() {
        if (seqProto is null) return;
        ImVec2 pos, livre;
        igGetCursorScreenPos(&pos);
        igGetContentRegionAvail(&livre);
        EntradaQuadro e;
        if (seqFila.length) {
            e = eventoSequenciador(seqFila[0]);
            seqFila = seqFila[1 .. $];
        }
        auto dl = igGetWindowDrawList();
        pincel.dl = dl;
        pincel.o = pos;
        ImDrawList_PushClipRect(dl, pos, ImVec2(pos.x + livre.x, pos.y + livre.y), true);
        seqProto.quadro(e, livre.x, livre.y, pincel);
        ImDrawList_PopClipRect(dl);
        igDummy(livre);
    }
}

/// Evento do roteiro -> entrada do protótipo, em coordenadas do widget.
private EntradaQuadro eventoSequenciador(JSONValue ev) {
    EntradaQuadro e;
    bool b(string k) { return (k in ev.object) !is null && ev[k].boolean; }
    double n(string k, double padrao) { return (k in ev.object) ? numero(ev[k]) : padrao; }
    if (auto ch = "chave" in ev.object) {
        immutable ti = cast(size_t) (*ch)[0].integer, ki = cast(size_t) (*ch)[1].integer;
        e.mx = seqProto.xDe(seqProto.trilhas[ti].chaves[ki].tique) + n("dx", 0);
        e.my = ti * seqProto.alturaTrilha - seqProto.topo + seqProto.alturaTrilha / 2 + n("dy", 0);
    } else if (auto q = "quadro" in ev.object) {
        e.mx = seqProto.xDe(quadroParaTique(cast(long) numero(*q), seqProto.taxa)) + n("dx", 0);
        e.my = n("trilha", 0) * seqProto.alturaTrilha - seqProto.topo + seqProto.alturaTrilha / 2 + n("dy", 0);
    } else {
        e.mx = n("x", -1);
        e.my = n("y", -1);
    }
    e.botao = b("botao");
    e.shift = b("shift");
    e.ctrl = b("ctrl");
    e.alt = b("alt");
    e.apagar = b("apagar");
    e.roda = n("roda", 0);
    return e;
}

/// P08: painel do protótipo de curvas; a entrada vem da fila do roteiro, um evento por quadro.
private final class PainelCurvas : Panel {
    PincelImGui pincel;
    bool enquadrar;
    this() {
        super("CurvasIVT", "Curvas IVT", false);
        pincel = new PincelImGui;
    }
    override void onBeginUpdate() {
        // Tamanho fixo para as medidas: a largura do painel Timeline na disposição padrão e
        // altura de um editor de curvas.
        igSetNextWindowPos(ImVec2(40, 120), ImGuiCond.Always);
        igSetNextWindowSize(ImVec2(1190, 420), ImGuiCond.Always);
        super.onBeginUpdate();
    }
    override void onUpdate() {
        if (curProto is null) return;
        ImVec2 pos, livre;
        igGetCursorScreenPos(&pos);
        igGetContentRegionAvail(&livre);
        curAltura = livre.y;
        if (enquadrar) {
            curProto.enquadrar(livre.x, livre.y);
            enquadrar = false;
        }
        EntradaQuadro e;
        if (curFila.length) {
            e = eventoCurvas(curFila[0], livre.y);
            curFila = curFila[1 .. $];
            curUltima = e;
            curUltima.roda = 0;
            curUltima.apagar = false;
        } else e = curUltima; // o mouse fica onde estava, com o botão como estava
        auto dl = igGetWindowDrawList();
        pincel.dl = dl;
        pincel.o = pos;
        ImDrawList_PushClipRect(dl, pos, ImVec2(pos.x + livre.x, pos.y + livre.y), true);
        auto sw = StopWatch(AutoStart.yes);
        curProto.quadro(e, livre.x, livre.y, pincel);
        curTempos ~= sw.peek.total!"usecs" / 1000.0;
        if (curTempos.length > 64) curTempos = curTempos[$ - 64 .. $];
        ImDrawList_PopClipRect(dl);
        igDummy(livre);
    }
}

/// Evento do roteiro -> entrada do protótipo de curvas (os comandos rodam antes do quadro).
private EntradaQuadro eventoCurvas(JSONValue ev, float altura) {
    import std.conv : to;
    EntradaQuadro e;
    bool b(string k) { return (k in ev.object) !is null && ev[k].boolean; }
    double n(string k, double padrao) { return (k in ev.object) ? numero(ev[k]) : padrao; }
    if (b("desfazer")) curProto.desfazer();
    if (b("refazer")) curProto.refazer();
    if (auto i = "interp" in ev.object) curProto.definirInterp((*i).str.to!Interp);
    if (auto m = "modo" in ev.object) curProto.definirModo((*m).str.to!ModoAlca);
    if (b("enquadrar")) curPainel.enquadrar = true;
    // "dq": deslocamento em quadros, somado a "dx"
    immutable double dx = n("dx", 0) + n("dq", 0) * curProto.taxa.tiquesPorQuadro / curProto.tpp;
    if (auto ch = "chave" in ev.object) {
        const k = curProto.curvas[cast(size_t) (*ch)[0].integer].chaves[cast(size_t) (*ch)[1].integer];
        curAncX = curProto.xDe(k.tique);
        curAncY = curProto.yDe(k.valor, altura);
        e.mx = curAncX + dx;
        e.my = curAncY + n("dy", 0);
    } else if (auto al = "alca" in ev.object) {
        const k = curProto.curvas[cast(size_t) (*al)[0].integer].chaves[cast(size_t) (*al)[1].integer];
        const a = (*al)[2].str == "saida" ? k.saida : k.entrada;
        curAncX = curProto.xDe(k.tique + a.dt);
        curAncY = curProto.yDe(k.valor + a.dv, altura);
        e.mx = curAncX + dx;
        e.my = curAncY + n("dy", 0);
    } else if (b("ancora")) {
        // relativo à última chave ou alça referida (que pode ter andado no arraste)
        e.mx = curAncX + dx;
        e.my = curAncY + n("dy", 0);
    } else {
        // x pelo quadro ("q") ou em pixels; y pelo valor ("v"), em pixels ou em fração da altura ("yf")
        e.mx = ("q" in ev.object) ? curProto.xDe(numero(ev["q"]) * curProto.taxa.tiquesPorQuadro) + dx : n("x", -1);
        e.my = ("v" in ev.object) ? curProto.yDe(numero(ev["v"]), altura) + n("dy", 0)
             : ("yf" in ev.object) ? n("yf", 0) * altura : n("y", -1);
    }
    e.botao = b("botao");
    e.shift = b("shift");
    e.ctrl = b("ctrl");
    e.alt = b("alt");
    e.apagar = b("apagar");
    e.roda = n("roda", 0);
    return e;
}

/// P08: AnimationLane.get nos casos do roteiro, em bits do float.
private JSONValue curvasOriginal(JSONValue entrada) {
    import std.conv : to;
    JSONValue[] casos;
    long total;
    auto sw = StopWatch(AutoStart.yes);
    foreach (cj; entrada["casos"].array) {
        AnimationLane lane;
        lane.interpolation = cj["modo"].str.to!InterpolateMode;
        foreach (k; cj["chaves"].array)
            lane.frames ~= Keyframe(cast(int) numero(k[0]), cast(float) numero(k[1]), cast(float) numero(k[2]));
        immutable bool snap = cj["snap"].boolean;
        JSONValue[] bs;
        foreach (a; cj["amostras"].array) {
            float v = lane.get(cast(float) numero(a), snap);
            bs ~= JSONValue(*cast(uint*) &v);
        }
        total += bs.length;
        JSONValue c = JSONValue(string[string].init);
        c["bits"] = JSONValue(bs);
        casos ~= c;
    }
    JSONValue r = JSONValue(string[string].init);
    r["casos"] = JSONValue(casos);
    r["amostras"] = total;
    r["tempo_ms"] = sw.peek.total!"usecs" / 1000.0;
    return r;
}

/// P08: animação com as trilhas do roteiro, aberta no modo Animação.
private void curvasAnimacao(JSONValue passo, ref JSONValue r) {
    import std.conv : to;
    import std.format : format;
    Puppet p = incActivePuppet();
    Animation a;
    a.timestep = 1.0 / cast(float) numero(passo["fps"]);
    a.length = cast(int) passo["quadros"].integer;
    a.leadIn = 0;
    a.leadOut = a.length;
    a.animationWeight = 1;
    // "gerar": {"trilhas": T, "chaves": K, "passo": P, "modo": "..."} cria T trilhas com K chaves a
    // cada P quadros e valores de um padrão fixo, sem passar as chaves pelo roteiro
    JSONValue[] trilhas = ("trilhas" in passo.object) ? passo["trilhas"].array : [];
    if (auto g = "gerar" in passo.object) {
        import std.math : sin;
        foreach (t; 0 .. (*g)["trilhas"].integer) {
            JSONValue[] ks;
            foreach (k; 0 .. (*g)["chaves"].integer)
                ks ~= JSONValue([JSONValue(k * (*g)["passo"].integer), JSONValue(sin(k * 0.37 + t * 1.3) * 0.8 + sin(k * 2.1) * 0.2),
                                 JSONValue(0.5)]);
            JSONValue tj = JSONValue(string[string].init);
            tj["modo"] = (*g)["modo"].str;
            tj["chaves"] = JSONValue(ks);
            trilhas ~= tj;
        }
    }
    foreach (i, tj; trilhas) {
        string nome = "ivt_p08_%d".format(i);
        Parameter param;
        foreach (q; p.parameters)
            if (q.name == nome) param = q;
        if (param is null) {
            param = new Parameter(nome, false);
            param.min = vec2(-100, -100);
            param.max = vec2(100, 100);
            p.parameters ~= param;
        }
        Keyframe[] ks;
        foreach (k; tj["chaves"].array)
            ks ~= Keyframe(cast(int) numero(k[0]), cast(float) numero(k[1]), cast(float) numero(k[2]));
        a.lanes ~= AnimationLane(param.uuid, new AnimationParameterRef(param, 0), ks, tj["modo"].str.to!InterpolateMode);
    }
    string nome = passo["nome"].str;
    p.getAnimations()[nome] = a;
    incSetEditMode(EditMode.AnimEdit); // antes: trocar de modo zera a animação atual
    incAnimationChange(nome);
    r["animacao"] = nome;
    r["trilhas"] = a.lanes.length;
    r["ok"] = incAnimationGet() !is null;
}

/// P08: converte as trilhas da animação atual, confere contra o player e abre o painel.
private void curvas(JSONValue passo, ref JSONValue r) {
    import std.conv : to;
    import std.math : floor;
    if ("original" in passo.object)
        foreach (panel; incPanels)
            if (panel.name == "Timeline") panel.visible = passo["original"].boolean;
    if ("abrir" in passo.object && !passo["abrir"].boolean) {
        curPainel.visible = false;
        r["ok"] = true;
        return;
    }
    auto ref_ = incAnimationGet();
    r["ok"] = ref_ !is null;
    if (ref_ is null) return;
    auto anim = ref_.animation;
    Taxa taxa = taxaDoTimestep(anim.timestep);
    immutable double tpq = taxa.tiquesPorQuadro;
    Curva[] cs;
    JSONValue[] conf;
    double tOrig = 0, tNova = 0;
    long nAmostras;
    foreach (ref lane; anim.lanes) {
        ChaveLegada[] fr;
        foreach (k; lane.frames) fr ~= ChaveLegada(k.frame, k.value, k.tension);
        auto c = doLegado(fr, cast(ModoLegado) lane.interpolation, taxa);
        c.nome = lane.paramRef && lane.paramRef.targetParam ? lane.paramRef.targetParam.name : "";
        // mesmas amostras no player do SDK (contínuo e "travar no FPS") e na curva convertida
        long diferentes, diferentesTravado, amostras;
        double erroMax = 0, erroMaxTravado = 0;
        immutable bool conferir = !("conferir" in passo.object) || passo["conferir"].boolean;
        immutable int fim = conferir ? anim.length * 8 + 9 : -8;
        // tempo das duas avaliações em bloco, antes da comparação
        {
            float soma = 0;
            auto sw = StopWatch(AutoStart.yes);
            foreach (j; -8 .. fim) soma += lane.get(j / 8.0f, false);
            tOrig += sw.peek.total!"nsecs";
            sw.reset();
            foreach (j; -8 .. fim) soma += avaliar(c, cast(double)(j / 8.0f) * tpq);
            tNova += sw.peek.total!"nsecs";
            r["_"] = soma; // o laço não some
        }
        foreach (j; -8 .. fim) {
            immutable float f = j / 8.0f;
            immutable float o = lane.get(f, false), ot = lane.get(f, true);
            immutable double nv = avaliar(c, cast(double) f * tpq), nt = avaliar(c, floor(f) * tpq);
            ++amostras;
            immutable double e1 = abs(nv - o), e2 = abs(nt - ot);
            diferentes += e1 > 1e-5;
            diferentesTravado += e2 > 1e-5;
            erroMax = max(erroMax, e1);
            erroMaxTravado = max(erroMaxTravado, e2);
        }
        nAmostras += amostras;
        JSONValue l = JSONValue(string[string].init);
        l["modo"] = lane.interpolation.to!string;
        l["chaves_originais"] = fr.length;
        l["chaves_novas"] = c.chaves.length;
        l["amostras"] = amostras;
        l["diferentes"] = diferentes;
        l["erro_max"] = erroMax;
        l["diferentes_travado"] = diferentesTravado;
        l["erro_max_travado"] = erroMaxTravado;
        conf ~= l;
        cs ~= c;
    }
    curProto = new EditorCurvas(cs, taxa, 1174, curAltura);
    curUltima = EntradaQuadro.init;
    curTempos = [];
    curPainel.enquadrar = true;
    curPainel.visible = true;
    igSetWindowFocus_Str("Curvas IVT###CurvasIVT");
    r["taxa"] = [taxa.num, taxa.den];
    r["curvas"] = cs.length;
    r["conferencia"] = JSONValue(conf);
    r.object.remove("_");
    r["ns_por_amostra_original"] = nAmostras ? tOrig / nAmostras : 0;
    r["ns_por_amostra_nova"] = nAmostras ? tNova / nAmostras : 0;
}

/// P08: estado do protótipo de curvas.
private void curvasEstado(ref JSONValue r) {
    import std.conv : to;
    r["ok"] = curProto !is null;
    if (curProto is null) return;
    r["selecionadas"] = curProto.selecionadas;
    r["vista"] = ["t0": curProto.t0, "tpp": curProto.tpp, "v0": curProto.v0, "vpp": curProto.vpp];
    r["altura"] = curAltura;
    r["primitivas"] = ["linhas": curProto.ultimo.linhas, "losangos": curProto.ultimo.losangos,
                       "retangulos": curProto.ultimo.retangulos];
    r["desfazer"] = curProto.desfazerPilha.length;
    r["refazer"] = curProto.refazerPilha.length;
    r["recalculos"] = curProto.recalculos;
    r["repeticoes"] = curProto.repeticoes;
    r["ms_prototipo"] = JSONValue(curTempos[$ - min(16, $) .. $]);
    curTempos = [];
    immutable double tpq = curProto.taxa.tiquesPorQuadro;
    JSONValue[] cs;
    foreach (ref c; curProto.curvas[0 .. min(4, $)]) {
        JSONValue[] ks;
        foreach (ref k; c.chaves[0 .. min(64, $)])
            ks ~= JSONValue(["q": JSONValue(k.tique / tpq), "v": JSONValue(k.valor), "interp": JSONValue(k.interp.to!string),
                             "modo": JSONValue(k.modo.to!string), "sel": JSONValue(k.sel),
                             "entrada": JSONValue([k.entrada.dt / tpq, k.entrada.dv]),
                             "saida": JSONValue([k.saida.dt / tpq, k.saida.dv])]);
        JSONValue cj = JSONValue(string[string].init);
        cj["nome"] = c.nome;
        cj["total"] = c.chaves.length;
        cj["chaves"] = JSONValue(ks);
        cs ~= cj;
    }
    r["curvas"] = JSONValue(cs);
}

/// P10: painel com a referência 3D renderizada a cada quadro (offscreen, no contexto do editor).
private final class PainelRef3D : Panel {
    this() { super("Ref3DIVT", "Referencia 3D IVT", false); }
    override void onBeginUpdate() {
        igSetNextWindowPos(ImVec2(40, 120), ImGuiCond.Always);
        igSetNextWindowSize(ImVec2(560, 600), ImGuiCond.Always);
        super.onBeginUpdate();
    }
    override void onUpdate() {
        if (r3d is null) return;
        auto sw = StopWatch(AutoStart.yes);
        r3d.render(r3dCamera, cabeca(r3dAngulos[0], r3dAngulos[1], r3dAngulos[2]), [0.12f, 0.12f, 0.14f, 1]);
        r3dTempos ~= sw.peek.total!"usecs" / 1000.0;
        if (r3dTempos.length > 64) r3dTempos = r3dTempos[$ - 64 .. $];
        igImage(cast(void*) cast(size_t) r3d.cor, ImVec2(r3d.largura, r3d.altura), ImVec2(0, 1), ImVec2(1, 0),
                ImVec4(1, 1, 1, 1), ImVec4(0, 0, 0, 0));
    }
}

/// Memória do processo (bytes residentes), para o teste de vazamento.
private long memoriaProcesso() {
    version (linux) {
        import std.file : readText;
        import std.string : split;
        import std.conv : to;
        try return readText("/proc/self/statm").split[1].to!long * 4096;
        catch (Exception) return -1;
    } else version (Windows) {
        import core.sys.windows.windows;
        struct Contadores {
            DWORD cb;
            DWORD PageFaultCount;
            size_t PeakWorkingSetSize, WorkingSetSize, QuotaPeakPagedPoolUsage, QuotaPagedPoolUsage,
                   QuotaPeakNonPagedPoolUsage, QuotaNonPagedPoolUsage, PagefileUsage, PeakPagefileUsage;
        }
        alias Fn = extern (Windows) BOOL function(HANDLE, Contadores*, DWORD);
        auto f = cast(Fn) GetProcAddress(GetModuleHandleA("kernel32.dll"), "K32GetProcessMemoryInfo");
        if (f is null) return -1;
        Contadores c;
        c.cb = Contadores.sizeof;
        return f(GetCurrentProcess(), &c, c.cb) ? cast(long) c.PagefileUsage : -1;
    } else return -1;
}

/// Esvazia a fila de erros do OpenGL (no máximo 16, para não travar se o contexto se perder).
private int[] errosGL() {
    int[] r;
    foreach (_; 0 .. 16) {
        immutable e = glGetError();
        if (e == GL_NO_ERROR) break;
        r ~= cast(int) e;
    }
    return r;
}

/// Percentis 50/95/99 e máximo de uma série de memória fixa (P15/Q13). O máximo é exato; os
/// percentis vêm da amostra quando passou de Serie.CAP valores ("amostrado": true).
version (Windows) private JSONValue percentis(ref const Serie s) {
    auto r = percentis(s.valores.dup);
    if (r.type == JSONType.null_) return r;
    r["max"] = s.maximo;
    r["n"] = s.n;
    r["amostrado"] = s.amostrado;
    return r;
}

/// Percentis 50/95/99 e máximo de uma lista de tempos (ms).
private JSONValue percentis(double[] v) {
    import std.algorithm.sorting : sort;
    if (!v.length) return JSONValue(null);
    auto o = v.dup;
    sort(o);
    double p(double q) { return o[min(o.length - 1, cast(size_t)(q * (o.length - 1) + 0.5))]; }
    return JSONValue(["p50": p(0.5), "p95": p(0.95), "p99": p(0.99), "max": o[$ - 1]]);
}

/// P15: ações da saída Spout2.
private void acaoSpout(string acao, JSONValue passo, ref JSONValue r) {
    import bindbc.sdl : SDL_MinimizeWindow, SDL_RestoreWindow, SDL_GetWindowFlags, SDL_WINDOW_MINIMIZED;
    import creator.core : incGetWindowPtr;
    if (acao == "janela") {
        if (passo["estado"].str == "minimizar") SDL_MinimizeWindow(incGetWindowPtr());
        else SDL_RestoreWindow(incGetWindowPtr());
        r["minimizada"] = (SDL_GetWindowFlags(incGetWindowPtr()) & SDL_WINDOW_MINIMIZED) != 0;
        r["ok"] = true;
        return;
    }
    version (Windows) {
        double num(string k, double p) { return (k in passo.object) ? numero(passo[k]) : p; }
        switch (acao) {
            case "spout":
                if (spSaida !is null) spSaida.fechar();
                spSaida = new SaidaSpout();
                spCongelado = false;
                auto sw = StopWatch(AutoStart.yes);
                r["ok"] = spSaida.abrir(passo["dll"].str, ("nome" in passo.object) ? passo["nome"].str : "InochiVTuber",
                                        ("cpu" in passo.object) && passo["cpu"].boolean,
                                        cast(int) num("largura", 0), cast(int) num("altura", 0));
                r["ms_abrir"] = sw.peek.total!"usecs" / 1000.0;
                if (!r["ok"].boolean) { r["erro"] = spSaida.erro; spSaida = null; }
                break;
            case "spout_congelar":
                if (spSaida is null) { r["ok"] = false; break; }
                spSaida.largura = cast(int) num("largura", spSaida.largura);
                spSaida.altura = cast(int) num("altura", spSaida.altura);
                spSaida.desenhar(incActivePuppet());
                spCongelado = true;
                auto px = spSaida.ler();
                write(passo["arquivo"].str, px);
                r["largura"] = spSaida.texL;
                r["altura"] = spSaida.texA;
                size_t transparentes, parciais;
                for (size_t i = 3; i < px.length; i += 4) {
                    if (px[i] == 0) transparentes++;
                    else if (px[i] < 255) parciais++;
                }
                r["pixels_transparentes"] = transparentes;
                r["pixels_parciais"] = parciais;
                r["ok"] = true;
                break;
            case "spout_estado":
                if (spSaida is null) { r["ok"] = false; break; }
                r["erros_antes"] = JSONValue(errosGL());
                auto e0 = capturarEstado();
                spSaida.desenhar(incActivePuppet());
                auto e1 = capturarEstado();
                r["estados_conferidos"] = e0.nomes.length;
                r["estado_diferente"] = JSONValue(e0.diferencas(e1));
                r["erros_gl"] = JSONValue(errosGL());
                r["ok"] = e0.diferencas(e1).length == 0;
                break;
            case "spout_fase":
                if (spSaida is null) { r["ok"] = false; break; }
                spSaida.novaFase(passo["nome"].str);
                r["quadros_ate_aqui"] = spSaida.mandados;
                r["ok"] = true;
                break;
            case "spout_fim":
                if (spSaida is null) { r["ok"] = false; break; }
                import std.json : parseJSON;
                r["spout"] = parseJSON(spSaida.info());
                r["quadros"] = spSaida.quadros;
                r["falhas"] = spSaida.falhas;
                r["trocas_de_tamanho"] = spSaida.trocasTamanho;
                r["ms_desenho"] = percentis(spSaida.msDesenho);
                r["ms_copia"] = percentis(spSaida.msCopia);
                r["ms_envio"] = percentis(spSaida.msEnvio);
                JSONValue[] fases;
                foreach (ref f; spSaida.fases)
                    fases ~= JSONValue(["nome": JSONValue(f.nome), "quadros": JSONValue(f.quadros),
                                        "fps": JSONValue(f.fps), "intervalo_ms": percentis(f.intervalosMs)]);
                r["fases"] = JSONValue(fases);
                spSaida.fechar();
                spSaida = null;
                r["erros_gl"] = JSONValue(errosGL());
                r["ok"] = true;
                break;
            default:
                r["ok"] = false;
        }
    } else {
        r["ok"] = false;
        r["erro"] = "Spout2 só existe no Windows";
    }
}

/// P10: ações da referência 3D.
private void acaoRef3D(string acao, JSONValue passo, ref JSONValue r) {
    import std.conv : to;
    import std.file : read;
    import creator.viewport : incViewportDraw;
    import std.functional : toDelegate;
    double num(string k, double p) { return (k in passo.object) ? numero(passo[k]) : p; }
    final switch (acao) {
        case "ref3d":
            auto sw = StopWatch(AutoStart.yes);
            ubyte[] lerArquivo(string p) { return cast(ubyte[]) read(p); }
            r3dCena = lerGltf(lerArquivo(passo["modelo"].str), ".", &lerArquivo);
            r["ms_leitura"] = sw.peek.total!"usecs" / 1000.0;
            if (r3d !is null) r3d.destruir();
            r["memoria_antes"] = memoriaProcesso();
            sw.reset();
            r3d = new Ref3D(r3dCena, cast(int) num("largura", 512), cast(int) num("altura", 512));
            glFinish();
            r["ms_envio"] = sw.peek.total!"usecs" / 1000.0;
            r["memoria_depois"] = memoriaProcesso();
            r["vertices"] = r3dCena.vertices;
            r["triangulos"] = r3dCena.triangulos;
            r["primitivas"] = r3dCena.primitivas.length;
            r["ok"] = true;
            break;
        case "ref3d_projecao":
            ubyte[3][] cores;
            foreach (c; passo["cores"].array) cores ~= [cast(ubyte) c[0].integer, cast(ubyte) c[1].integer, cast(ubyte) c[2].integer];
            JSONValue[] casos;
            auto antesProj = errosGL();
            int[] errosProj;
            foreach (i, cj; passo["casos"].array) {
                Camera cam;
                cam.perspectiva = !("perspectiva" in cj.object) || cj["perspectiva"].boolean;
                auto a = cj["angulos"].array;
                auto sw = StopWatch(AutoStart.yes);
                r3d.render(cam, cabeca(numero(a[0]), numero(a[1]), numero(a[2])));
                glFinish();
                immutable double msRender = sw.peek.total!"usecs" / 1000.0;
                errosProj ~= errosGL();
                sw.reset();
                auto px = r3d.lerPixels();
                immutable double msLeitura = sw.peek.total!"usecs" / 1000.0;
                if (auto sv = "salvar" in passo.object)
                    if (auto arq = i.to!string in sv.object) write(arq.str, px);
                JSONValue[] ms;
                foreach (m; marcas(px, r3d.largura, r3d.altura, cores)) ms ~= JSONValue([m.pixels, m.x, m.y]);
                long fundo, frente;
                foreach (k; 0 .. px.length / 4) (px[k * 4 + 3] == 0 ? fundo : frente)++;
                JSONValue c = JSONValue(string[string].init);
                c["marcas"] = JSONValue(ms);
                c["pixels_desenhados"] = frente;
                c["ms_render"] = msRender;
                c["ms_leitura"] = msLeitura;
                casos ~= c;
            }
            JSONValue o = JSONValue(string[string].init);
            o["casos"] = JSONValue(casos);
            o["largura"] = r3d.largura;
            o["altura"] = r3d.altura;
            errosProj ~= errosGL();
            o["erros_antes"] = JSONValue(antesProj);
            o["erros_gl"] = JSONValue(errosProj);
            write(passo["saida"].str, o.toString());
            r["casos"] = casos.length;
            r["ok"] = true;
            break;
        case "ref3d_conflito":
            int w, h;
            inGetViewport(w, h);
            ubyte[] antes = new ubyte[inViewportDataLength()], depois = new ubyte[inViewportDataLength()];
            immutable bool controle = ("controle" in passo.object) && passo["controle"].boolean;
            JSONValue[] casos;
            long iguais;
            // erros do OpenGL separados por quem os gerou
            JSONValue errosInochi = JSONValue(int[].init), errosEstado = JSONValue(int[].init),
                      errosRef3d = JSONValue(int[].init);
            r["erros_antes"] = JSONValue(errosGL());
            // a física do boneco anda a cada desenho (o tempo corre 1/60 s por chamada): parada aqui,
            // dois desenhos seguidos têm de dar a mesma imagem (a base), senão a comparação não vale
            immutable bool drivers0 = incActivePuppet().enableDrivers;
            auto automacoes0 = incActivePuppet().automation;
            incActivePuppet().enableDrivers = false;
            incActivePuppet().automation = null;
            scope (exit) {
                incActivePuppet().enableDrivers = drivers0;
                incActivePuppet().automation = automacoes0;
            }
            r["fisica_parada"] = JSONValue(drivers0);
            r["automacoes_paradas"] = automacoes0.length;
            {
                incViewportDraw();
                inDumpViewport(antes);
                incViewportDraw();
                inDumpViewport(depois);
                long base;
                foreach (k; 0 .. antes.length) base += antes[k] != depois[k];
                r["base_bytes_diferentes"] = base;
                foreach (e; errosGL()) errosInochi.array ~= JSONValue(e);
            }
            foreach (aj; passo["casos"].array) {
                incViewportDraw();
                inDumpViewport(antes);
                foreach (e; errosGL()) errosInochi.array ~= JSONValue(e);
                auto e0 = capturarEstado();
                foreach (e; errosGL()) errosEstado.array ~= JSONValue(e);
                r3d.render(r3dCamera, cabeca(numero(aj[0]), numero(aj[1]), numero(aj[2])));
                foreach (e; errosGL()) errosRef3d.array ~= JSONValue(e);
                // controle: um estado que o Inochi2D não redefine (polígonos em linhas) fica de propósito
                if (controle) glPolygonMode(GL_FRONT_AND_BACK, GL_LINE);
                auto e1 = capturarEstado();
                incViewportDraw();
                inDumpViewport(depois);
                if (controle) glPolygonMode(GL_FRONT_AND_BACK, GL_FILL);
                foreach (e; errosGL()) errosInochi.array ~= JSONValue(e);
                long diferentes;
                foreach (k; 0 .. antes.length) diferentes += antes[k] != depois[k];
                long naoVazio;
                foreach (k; 0 .. antes.length / 4) naoVazio += antes[k * 4 + 3] != 0;
                JSONValue c = JSONValue(string[string].init);
                c["bytes_diferentes"] = diferentes;
                c["pixels_da_cena"] = naoVazio;
                JSONValue[] dif;
                foreach (d; e0.diferencas(e1)) dif ~= JSONValue(d);
                c["estado_diferente"] = JSONValue(dif);
                casos ~= c;
                iguais += diferentes == 0 && dif.length == 0;
            }
            r["viewport"] = [w, h];
            r["estados_conferidos"] = capturarEstado().nomes.length;
            r["casos"] = JSONValue(casos);
            r["iguais"] = iguais;
            r["erros_inochi2d"] = errosInochi;
            r["erros_captura"] = errosEstado;
            r["erros_ref3d"] = errosRef3d;
            r["ok"] = true;
            break;
        case "ref3d_ciclos":
            import core.memory : GC;
            immutable int n = cast(int) num("n", 100), L = cast(int) num("largura", 512), A = cast(int) num("altura", 512);
            immutable bool proprio = ("programa_proprio" in passo.object) && passo["programa_proprio"].boolean;
            GC.collect();
            r["erros_antes"] = JSONValue(errosGL());
            immutable long mem0 = memoriaProcesso();
            Objetos todos;
            auto sw = StopWatch(AutoStart.yes);
            long[] memorias, heapGC;
            foreach (i; 0 .. n) {
                auto x = new Ref3D(r3dCena, L, A, proprio);
                x.render(r3dCamera, cabeca(i, 0, 0));
                x.redimensionar(L / 2, A / 2);
                x.render(r3dCamera, cabeca(0, i, 0));
                x.redimensionar(L, A);
                auto o = x.destruir();
                todos.texturas ~= o.texturas;
                todos.framebuffers ~= o.framebuffers;
                todos.renderbuffers ~= o.renderbuffers;
                todos.buffers ~= o.buffers;
                todos.vaos ~= o.vaos;
                todos.programas ~= o.programas;
                todos.shaders ~= o.shaders;
                if (i % 25 == 24) {
                    glFinish();
                    GC.collect();
                    memorias ~= memoriaProcesso();
                    // o que o coletor do D reservou (usado + livre): separa o D do driver
                    heapGC ~= cast(long) (GC.stats().usedSize + GC.stats().freeSize);
                }
            }
            glFinish();
            r["ms_por_ciclo"] = sw.peek.total!"usecs" / 1000.0 / n;
            GC.collect();
            r["memoria_antes"] = mem0;
            r["memoria_por_25_ciclos"] = JSONValue(memorias);
            r["heap_gc_por_25_ciclos"] = JSONValue(heapGC);
            r["objetos_criados"] = todos.texturas.length + todos.framebuffers.length + todos.renderbuffers.length
                + todos.buffers.length + todos.vaos.length + todos.programas.length + todos.shaders.length;
            r["objetos_vivos"] = vivos(todos);
            r["erros_gl"] = JSONValue(errosGL());
            r["ok"] = true;
            break;
        case "ref3d_fim":
            r3dPainel.visible = false;
            r["erros_antes"] = JSONValue(errosGL());
            auto o = r3d.destruir();
            r3d = null;
            r["objetos_vivos"] = vivos(o);
            r["programa_comum_vivo"] = programaComumVivo();
            r["erros_gl"] = JSONValue(errosGL());
            r["ok"] = true;
            break;
        case "ref3d_painel":
            if ("angulos" in passo.object)
                foreach (k; 0 .. 3) r3dAngulos[k] = numero(passo["angulos"][k]);
            if ("perspectiva" in passo.object) r3dCamera.perspectiva = passo["perspectiva"].boolean;
            r3dPainel.visible = !("abrir" in passo.object) || passo["abrir"].boolean;
            if (r3dPainel.visible) igSetWindowFocus_Str("Referencia 3D IVT###Ref3DIVT");
            r["ms_render_mediana"] = () {
                import std.algorithm : sort;
                auto t = r3dTempos.dup;
                sort(t);
                return t.length ? t[$ / 2] : -1.0;
            }();
            r3dTempos = [];
            r["ok"] = true;
            break;
    }
}

/// P09: relógio do Inochi2D durante a simulação da física (o roteiro dá o tempo de cada quadro).
private __gshared double fisTempo = 0;
private double tempoFisica() { return fisTempo; }

/// P09: SimplePhysics do SDK em bonecos de teste; cada caso tem a configuração do nó e os quadros
/// [t, x, y] (tempo em segundos e posição da âncora em pixels).
private JSONValue fisicaOriginal(JSONValue entrada) {
    JSONValue[] casos;
    long quadros;
    double nsTotal = 0;
    double num(JSONValue o, string k, double padrao) { return (k in o.object) ? numero(o[k]) : padrao; }
    inSetTimingFunc(&tempoFisica);
    foreach (cj; entrada["casos"].array) {
        auto cfg = cj["config"];
        auto p = new Puppet();
        auto ancora = new Node(p.root);
        ancora.name = "ancora";
        auto fis = new SimplePhysics(ancora);
        fis.name = "fisica";
        auto param = new Parameter("ivt_p09", true);
        p.parameters ~= param;
        fis.param = param;
        fis.modelType_ = ("mola" in cfg.object) && cfg["mola"].boolean ? PhysicsModel.SpringPendulum : PhysicsModel.Pendulum;
        fis.mapMode = ParamMapMode.AngleLength;
        fis.gravity = cast(float) num(cfg, "gravidade", 1);
        fis.length = cast(float) num(cfg, "comprimento", 100);
        fis.frequency = cast(float) num(cfg, "frequencia", 1);
        fis.angleDamping = cast(float) num(cfg, "amort_angulo", 0.5);
        fis.lengthDamping = cast(float) num(cfg, "amort_comprimento", 0.5);
        p.physics.gravity = cast(float) num(cfg, "gravidade_boneco", 9.8);
        p.physics.pixelsPerMeter = cast(float) num(cfg, "pixels_por_metro", 1000);
        p.rescanNodes();
        auto qs = cj["quadros"].array;
        ancora.localTransform.translation = vec3(cast(float) numero(qs[0][1]), cast(float) numero(qs[0][2]), 0);
        p.root.transformChanged();
        fis.reset();
        fisTempo = numero(qs[0][0]);
        inUpdate(); // o primeiro quadro tem passo zero
        JSONValue[] bits;
        auto sw = StopWatch(AutoStart.yes);
        foreach (q; qs) {
            fisTempo = numero(q[0]);
            inUpdate();
            ancora.localTransform.translation = vec3(cast(float) numero(q[1]), cast(float) numero(q[2]), 0);
            p.update();
            float[4] v = [fis.output.x, fis.output.y, param.value.x, param.value.y];
            foreach (f; v) bits ~= JSONValue(*cast(uint*) &f);
        }
        nsTotal += sw.peek.total!"nsecs";
        quadros += qs.length;
        JSONValue c = JSONValue(string[string].init);
        c["bits"] = JSONValue(bits);
        casos ~= c;
    }
    // devolve o relógio ao roteiro: o próximo quadro do editor volta a ter passo de 1/60 s
    fisTempo = tempo;
    inUpdate();
    inSetTimingFunc(&tempoFixo);
    JSONValue r = JSONValue(string[string].init);
    r["casos"] = JSONValue(casos);
    r["quadros"] = quadros;
    r["us_por_quadro"] = quadros ? nsTotal / 1000.0 / quadros : 0;
    return r;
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
    // Q13: na queda, grava falha.txt (quem chamou) e falha.dmp nessa pasta
    version (Windows) instalarFalha(environment.get("IVT_FALHA_DIR", null));
    JSONValue doc = parseJSON(readText(roteiro));
    saida = doc["saida"].str;
    passos = doc["passos"].array;
    espera = cast(int) ("quadros_iniciais" in doc ? doc["quadros_iniciais"].integer : 30);
    relogio = StopWatch(AutoStart.yes);
    inSetTimingFunc(&tempoFixo);
    seqPainel = new PainelSequenciador;
    seqPainel.init_();
    incAddPanel(seqPainel);
    curPainel = new PainelCurvas;
    curPainel.init_();
    incAddPanel(curPainel);
    r3dPainel = new PainelRef3D;
    r3dPainel.init_();
    incAddPanel(r3dPainel);
    ativo = true;
    gravar();
}

/// P19: todos os parâmetros numa senoide própria, determinística pelo índice, para a carga do
/// editor parecer a de uma live (física e deformações mexendo) sem depender do rastreamento.
private void moverParametros() {
    import std.math : sin, PI;
    double t = (MonoTime.currTime - moverInicio).total!"usecs" / 1e6;
    foreach (i, param; incActivePuppet().parameters) {
        double f = moverHz * (0.5 + (i * 0.37) % 1.0);
        double fx = 0.5 + 0.45 * sin(2 * PI * f * t + i * 1.3);
        double fy = param.isVec2 ? 0.5 + 0.45 * sin(2 * PI * f * 0.8 * t + i * 2.1) : 0.5;
        param.normalizedValue = vec2(cast(float) fx, cast(float) fy);
    }
    moverQuadros++;
}

/// Chamado uma vez por quadro, depois de incUpdate().
void incAutomacaoPasso() {
    if (!ativo || terminou) return;
    tempo += PASSO_TEMPO;
    if (movendo && incActivePuppet() !is null) moverParametros();
    version (Windows) if (spSaida !is null && incActivePuppet() !is null) {
        // P15: roda em todo quadro, inclusive com a janela minimizada (o editor para de desenhar
        // a interface nesse caso, mas o laço continua)
        if (!spCongelado) spSaida.desenhar(incActivePuppet());
        spSaida.enviar();
    }
    if (seqFila.length || curFila.length) return; // o painel consome um evento por quadro
    if (medindo > 0) {
        auto agora = MonoTime.currTime;
        auto io = igGetIO();
        medTempos ~= (agora - medUltimo).total!"usecs" / 1000.0;
        medVertices ~= io.MetricsRenderVertices;
        medIndices ~= io.MetricsRenderIndices;
        medUltimo = agora;
        if (medTempos.length == 1)
            igSetWindowFocus_Str(medJanela.ptr); // traz a aba do painel para a frente, se estiver numa doca
        if (--medindo == 0) {
            ImGuiWindow* w = igFindWindowByName(medJanela.ptr);
            if (w !is null) {
                registros[medIndice]["timeline_tamanho"] = [w.Size.x, w.Size.y];
                registros[medIndice]["timeline_pula_itens"] = w.SkipItems;
            }
            registros[medIndice]["quadros_ms"] = JSONValue(medTempos);
            registros[medIndice]["vertices"] = JSONValue(medVertices);
            registros[medIndice]["indices"] = JSONValue(medIndices);
            gravar();
        }
        return;
    }
    if (incSaveRunning()) quadrosSalvando++;
    if (espera > 0) {
        espera--;
        return;
    }
    if (comPrazo) {
        if (MonoTime.currTime < prazo) return;
        comPrazo = false;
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
            case "salvar_e_editar":
                r["arquivo"] = passo["arquivo"].str;
                incActivePuppet().populateTextureSlots();
                salvoEsperado = inWriteINPPuppetMemory(incActivePuppet());
                quadrosSalvando = 0;
                auto parada = StopWatch(AutoStart.yes);
                r["ok"] = incSaveStart(passo["arquivo"].str);
                r["janela_parada_ms"] = parada.peek.total!"usecs" / 1000.0;
                foreach (no; incActivePuppet().findNodesType!Part(incActivePuppet().root)) no.name = "editado";
                if (incActivePuppet().textureSlots.length > 0) {
                    Texture primeira = incActivePuppet().textureSlots[0];
                    primeira.setData(new ubyte[primeira.width*primeira.height*primeira.channels]);
                }
                r["gravando_ao_editar"] = incSaveRunning();
                espera = 0;
                break;
            case "conferir_salvo":
                r["arquivo"] = passo["arquivo"].str;
                r["quadros_salvando"] = quadrosSalvando;
                r["salvou"] = incSaveWait();
                r["ok"] = read(passo["arquivo"].str) == salvoEsperado;
                break;
            case "copia_automatica":
                // Mesmo caminho do relógio da cópia automática (incCheckAutosave), sem esperar
                r["ok"] = incAutosaveProject(incProjectPath());
                break;
            case "restaurar_copia":
                // Botão "Restaurar" da janela de recuperação
                r["arquivo"] = passo["arquivo"].str;
                r["ok"] = incRestoreAutosave(passo["arquivo"].str);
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
            case "historico":
                historico(r);
                break;
            case "desfazer":
                r["ok"] = incActionCanUndo();
                incActionUndo();
                historico(r);
                break;
            case "refazer":
                r["ok"] = incActionCanRedo();
                incActionRedo();
                historico(r);
                break;
            case "selecionar":
                Node alvo = "no" in passo ? noPeloNome(passo["no"].str) : null;
                incSelectNode(alvo);
                r["ok"] = alvo !is null || "no" !in passo;
                break;
            case "editar":
                editar(passo, r);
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
            case "animacao_original":
                write(passo["saida"].str, animacaoOriginal(parseJSON(readText(passo["entrada"].str))).toString());
                r["ok"] = true;
                break;
            case "linha_do_tempo":
                linhaDoTempo(passo, r);
                break;
            case "medir":
                medJanela = ("janela" in passo.object) ? passo["janela"].str ~ "\0" : "Timeline###Timeline\0";
                medindo = cast(int) passo["quadros"].integer;
                medIndice = registros.length;
                medUltimo = MonoTime.currTime;
                medTempos = [];
                medVertices = [];
                medIndices = [];
                espera = 0;
                r["ok"] = true;
                break;
            case "sequenciador":
                sequenciador(passo, r);
                break;
            case "sequenciador_entrada":
                seqFila = passo["eventos"].array.dup;
                espera = 0;
                r["eventos"] = seqFila.length;
                r["ok"] = seqProto !is null;
                break;
            case "sequenciador_estado":
                r["ok"] = seqProto !is null;
                if (seqProto !is null) {
                    r["selecionadas"] = seqProto.selecionadas;
                    r["tiques_por_pixel"] = seqProto.tpp;
                    r["inicio"] = seqProto.inicio;
                    r["primitivas"] = ["linhas": seqProto.ultimo.linhas, "losangos": seqProto.ultimo.losangos,
                                       "retangulos": seqProto.ultimo.retangulos];
                    JSONValue[] trs;
                    foreach (t; seqProto.trilhas[0 .. min(8, $)]) {
                        JSONValue[] qs;
                        foreach (k; t.chaves)
                            qs ~= JSONValue(tiqueParaQuadro(k.tique, seqProto.taxa));
                        trs ~= JSONValue(qs);
                    }
                    r["quadros"] = JSONValue(trs);
                }
                break;
            case "sequenciador_aplicar":
                long[][] quadros;
                auto ex = paraQuadros(seqProto.trilhas, seqProto.taxa, quadros);
                auto anim = incAnimationGet().animation;
                foreach (ti, ref lane; anim.lanes) {
                    Keyframe[] ks;
                    size_t j;
                    foreach (k; seqProto.trilhas[ti].chaves) {
                        immutable q = quadroMaisProximo(k.tique, seqProto.taxa);
                        if (ks.length && ks[$ - 1].frame == q) {
                            ks[$ - 1] = Keyframe(cast(int) q, k.valor, k.tensao);
                            continue;
                        }
                        ks ~= Keyframe(cast(int) q, k.valor, k.tensao);
                    }
                    lane.frames = ks;
                }
                r["chaves"] = ex.chaves;
                r["deslocadas"] = ex.deslocadas;
                r["fundidas"] = ex.fundidas;
                r["ok"] = true;
                break;
            case "animacao_estado":
                auto anims = incActivePuppet().getAnimations();
                string nomeA = passo["nome"].str;
                r["ok"] = (nomeA in anims) !is null;
                if (auto a = nomeA in anims) {
                    r["timestep"] = cast(double) a.timestep;
                    r["quadros_total"] = a.length;
                    JSONValue[] trs;
                    foreach (lane; a.lanes[0 .. min(8, $)]) {
                        JSONValue[] qs;
                        foreach (k; lane.frames)
                            qs ~= JSONValue(k.frame);
                        trs ~= JSONValue(qs);
                    }
                    r["quadros"] = JSONValue(trs);
                    r["trilhas"] = a.lanes.length;
                }
                break;
            case "mover":
                if (incActivePuppet() is null) { r["ok"] = false; break; }
                bool ligar = !("ligar" in passo.object) || passo["ligar"].boolean;
                if (ligar) {
                    moverHz = ("hz" in passo.object) ? numero(passo["hz"]) : 0.5;
                    moverInicio = MonoTime.currTime;
                    moverQuadros = 0;
                } else {
                    r["quadros_movidos"] = moverQuadros;
                    foreach (param; incActivePuppet().parameters) param.value = param.defaults;
                }
                movendo = ligar;
                r["parametros"] = incActivePuppet().parameters.length;
                r["ok"] = true;
                break;
            case "cair_teste":
                // Q13: confere o registro de queda (ivt_falha) com a mesma queda do notebook do dono:
                // chamada por um ponteiro de função nulo. Só no build de automação.
                {
                    static __gshared void function() nulo;
                    gravar();
                    nulo();
                }
                r["ok"] = false;
                break;
            case "esperar_s":
                import core.time : msecs;
                prazo = MonoTime.currTime + msecs(cast(long)(numero(passo["segundos"]) * 1000));
                comPrazo = true;
                r["ok"] = true;
                break;
            case "spout", "spout_congelar", "spout_estado", "spout_fase", "spout_fim", "janela":
                acaoSpout(acao, passo, r);
                break;
            case "ref3d", "ref3d_projecao", "ref3d_conflito", "ref3d_ciclos", "ref3d_painel", "ref3d_fim":
                acaoRef3D(passo["acao"].str, passo, r);
                break;
            case "fisica_original":
                write(passo["saida"].str, fisicaOriginal(parseJSON(readText(passo["entrada"].str))).toString());
                r["ok"] = true;
                break;
            case "curvas_original":
                write(passo["saida"].str, curvasOriginal(parseJSON(readText(passo["entrada"].str))).toString());
                r["ok"] = true;
                break;
            case "curvas_animacao":
                curvasAnimacao(passo, r);
                break;
            case "curvas":
                curvas(passo, r);
                break;
            case "curvas_entrada":
                curFila = passo["eventos"].array.dup;
                espera = 0;
                r["eventos"] = curFila.length;
                r["ok"] = curProto !is null;
                break;
            case "curvas_estado":
                curvasEstado(r);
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

/// P07: o tempo do Inochi2D como o editor o usa, sem a interface.
private JSONValue animacaoOriginal(JSONValue entrada) {
    import std.math : round;
    JSONValue[] tocar, serial;
    immutable duracao = numero(entrada["duracao_s"]);
    foreach (fj; entrada["fps"].array) {
        immutable double fps = numero(fj);
        foreach (rj; entrada["taxas_app"].array) {
            immutable double taxa = numero(rj);
            Puppet p = new Puppet();
            Animation a;
            a.timestep = 1.0 / cast(float) fps; // como a janela de animação (float[] de FPS)
            a.length = cast(int)(duracao * fps * 1.1) + 10; // folga: o relógio em float pode adiantar
            a.leadIn = 0;
            a.leadOut = 0;
            a.animationWeight = 1;
            p.getAnimations()["t"] = a;
            auto player = new AnimationPlayer(p);
            auto ref_ = player.play("t");
            immutable float dt = cast(float)(1.0 / taxa);
            immutable long passos = cast(long) round(duracao * taxa);
            double erroMax = 0, erroFinal = 0, tempoErroMaxMs = 0;
            long quadroErrado = 0, pontos = 0;
            foreach (k; 1 .. passos + 1) {
                player.update(dt);
                if (k % cast(long) taxa != 0 && k != passos) continue;
                immutable double t = k / taxa;
                immutable double esperado = t * fps;
                immutable double erro = ref_.hframe - esperado;
                if (abs(erro) > abs(erroMax)) erroMax = erro;
                immutable double tSdk = ref_.seconds + ref_.miliseconds / 1000.0;
                if (abs(tSdk - t) * 1000 > abs(tempoErroMaxMs)) tempoErroMaxMs = (tSdk - t) * 1000;
                if (ref_.frame != cast(long) round(esperado)) ++quadroErrado;
                ++pontos;
                erroFinal = erro;
            }
            JSONValue linha = JSONValue(string[string].init);
            linha["fps"] = fps;
            linha["taxa_app"] = taxa;
            linha["timestep"] = cast(double) a.timestep;
            linha["fps_reportado"] = ref_.fps();
            linha["pontos"] = pontos;
            linha["erro_hframe_max"] = erroMax;
            linha["erro_hframe_final"] = erroFinal;
            linha["quadro_diferente_do_arredondado"] = quadroErrado;
            linha["erro_relogio_max_ms"] = tempoErroMaxMs;
            tocar ~= linha;
        }
        // Serializar e ler de volta uma animação com uma trilha
        Puppet p = new Puppet();
        Parameter param = new Parameter("ivt_p07", false);
        p.parameters ~= param;
        Animation a;
        a.timestep = 1.0 / cast(float) fps;
        a.length = 100;
        a.leadIn = 3;
        a.leadOut = 97;
        a.animationWeight = 1;
        a.lanes ~= AnimationLane(param.uuid, new AnimationParameterRef(param, 0),
            [Keyframe(0, 0.0f, 0.5f), Keyframe(37, 0.25f, 0.3f), Keyframe(99, 1.0f, 0.5f)], InterpolateMode.Cubic);
        string json = inToJson(a);
        Animation b = inLoadJsonDataFromMemory!Animation(json);
        b.finalize(p);
        JSONValue linha = JSONValue(string[string].init);
        linha["fps"] = fps;
        linha["json"] = json;
        linha["timestep_igual"] = a.timestep == b.timestep;
        linha["campos_iguais"] = a.length == b.length && a.leadIn == b.leadIn && a.leadOut == b.leadOut
            && a.additive == b.additive && a.animationWeight == b.animationWeight;
        bool chaves = b.lanes.length == 1 && b.lanes[0].frames.length == 3 && b.lanes[0].interpolation == InterpolateMode.Cubic
            && b.lanes[0].paramRef !is null && b.lanes[0].paramRef.targetParam is param;
        if (chaves)
            foreach (i, k; a.lanes[0].frames)
                chaves = chaves && k.frame == b.lanes[0].frames[i].frame && k.value == b.lanes[0].frames[i].value
                    && k.tension == b.lanes[0].frames[i].tension;
        linha["chaves_iguais"] = chaves;
        linha["json_igual_ao_reescrito"] = json == inToJson(b);
        serial ~= linha;
    }
    JSONValue saida = JSONValue(string[string].init);
    saida["tocar"] = JSONValue(tocar);
    saida["serializar"] = JSONValue(serial);
    return saida;
}

/// P07: abre ou fecha o protótipo do sequenciador sobre a animação atual.
private void sequenciador(JSONValue passo, ref JSONValue r) {
    if ("original" in passo.object)
        foreach (panel; incPanels)
            if (panel.name == "Timeline") panel.visible = passo["original"].boolean;
    if ("abrir" in passo.object && !passo["abrir"].boolean) {
        seqPainel.visible = false;
        r["ok"] = true;
        return;
    }
    auto ref_ = incAnimationGet();
    r["ok"] = ref_ !is null;
    if (ref_ is null) return;
    auto anim = ref_.animation;
    Taxa taxa = taxaDoTimestep(anim.timestep);
    Trilha[] trilhas;
    foreach (lane; anim.lanes) {
        Trilha t;
        t.nome = lane.paramRef && lane.paramRef.targetParam ? lane.paramRef.targetParam.name : "";
        foreach (k; lane.frames)
            t.chaves ~= Chave(quadroParaTique(k.frame, taxa), k.value, k.tension);
        trilhas ~= t;
    }
    seqProto = new Sequenciador(trilhas, taxa, quadroParaTique(max(anim.length - 1, 0), taxa));
    seqPainel.visible = true;
    igSetWindowFocus_Str("Sequenciador IVT###SequenciadorIVT");
    r["taxa"] = [taxa.num, taxa.den];
    r["trilhas"] = trilhas.length;
}

/// P07: animação de teste aberta no modo Animação com o painel Timeline visível.
private void linhaDoTempo(JSONValue passo, ref JSONValue r) {
    Puppet p = incActivePuppet();
    immutable trilhas = cast(int) passo["trilhas"].integer;
    immutable chaves = cast(int) passo["chaves_por_trilha"].integer;
    Animation a;
    a.timestep = 1.0 / cast(float) numero(passo["fps"]);
    a.length = cast(int) passo["quadros"].integer;
    a.leadIn = 0;
    a.leadOut = a.length;
    a.animationWeight = 1;
    foreach (i; 0 .. trilhas) {
        import std.format : format;
        string nome = "ivt_p07_%d".format(i);
        Parameter param;
        foreach (q; p.parameters)
            if (q.name == nome) param = q;
        if (param is null) {
            param = new Parameter(nome, false);
            p.parameters ~= param;
        }
        Keyframe[] ks;
        foreach (k; 0 .. chaves)
            ks ~= Keyframe(chaves > 1 ? cast(int)(cast(long) k * (a.length - 1) / (chaves - 1)) : 0, (k % 2) * 1.0f, 0.5f);
        a.lanes ~= AnimationLane(param.uuid, new AnimationParameterRef(param, 0), ks, InterpolateMode.Linear);
    }
    import std.format : format;
    string nome = "ivt_p07_%d_%d".format(trilhas, a.length);
    p.getAnimations()[nome] = a;
    incSetEditMode(EditMode.AnimEdit); // antes: trocar de modo zera a animação atual
    incAnimationChange(nome);
    bool painel = false;
    foreach (panel; incPanels)
        if (panel.name == "Timeline") {
            panel.visible = true;
            painel = true;
        }
    r["animacao"] = nome;
    r["painel_timeline"] = painel;
    r["ok"] = painel;
}

/// B05: nó pelo nome, sem contar o \0 que o campo de texto do Inspector deixa no fim.
private Node noPeloNome(string nome) {
    import std.string : fromStringz, toStringz;
    foreach (no; incActivePuppet().findNodesType!Node(incActivePuppet().root))
        if (no.name.toStringz.fromStringz == nome) return no;
    return null;
}

/// B05: uma edição, pelas mesmas funções que os painéis, menus e janelas chamam.
private void editar(JSONValue passo, ref JSONValue r) {
    import creator.actions;
    import creator.utils.repair : incAttemptRepairPuppet, incPremultTextures, incRegenerateNodeIDs;
    import creator.windows.kramerge : KRAMergeWindow;
    import creator.windows.psdmerge : PSDMergeWindow;
    import std.conv : to;

    // As janelas guardam as opções em membros privados.
    void mesclar(T)(T janela) {
        __traits(getMember, janela, "renameMapped") = true;
        __traits(getMember, janela, "retranslateMapped") = true;
        janela.automacaoMesclar();
    }

    Node no = "no" in passo ? noPeloNome(passo["no"].str) : null;
    r["ok"] = no !is null || "no" !in passo;
    if (!r["ok"].boolean) return;
    switch (passo["edicao"].str) {
        case "renomear":
            // uma tecla por vez, como o campo de texto
            incBeginRename();
            string nome = passo["valor"].str;
            foreach (i; 1 .. nome.length + 1) {
                string antes = no.name;
                no.name = nome[0 .. i];
                incActionPush(new NodeRenameAction(no, antes));
            }
            break;
        case "mistura":
            immutable modo = passo["valor"].str.to!BlendMode;
            if (auto parte = cast(Part) no) incSetBlendingMode(parte, modo);
            else incSetBlendingMode(cast(Composite) no, modo);
            break;
        case "textura":
            auto acao = new PartTexturesAction([cast(Part) no]);
            auto usage = passo["slot"].str.to!TextureUsage;
            (cast(Part) no).textures[usage] = "arquivo" in passo ? new Texture(ShallowTexture(passo["arquivo"].str, 4)) : null;
            incActivePuppet().populateTextureSlots();
            acao.push();
            break;
        case "arrastar":
            // três avanços do mesmo campo, como o arraste do Inspector: um passo só no histórico
            float* x = passo["campo"].str == "malha" ? &(cast(Drawable) no).getMesh().origin.vector[0]
                : &no.localTransform.translation.vector[0];
            immutable inicio = *x;
            foreach (i; 1 .. 4) {
                *x = inicio + i * cast(float) numero(passo["valor"]) / 3;
                incActionPush(new NodeValueChangeAction!(Node, float)("X", no, inicio, *x, x));
            }
            break;
        case "propagar":
            incSetPropagateMeshGroup(cast(Composite) no, passo["valor"].boolean);
            break;
        case "visivel":
            incSetNodeEnabled(no, passo["valor"].boolean);
            break;
        case "centralizar":
            incRecalculateNodeOrigin(no);
            break;
        case "duplicar":
            r["ok"] = incDuplicateNode(no) !is null;
            break;
        case "mesclar_psd":
            mesclar(new PSDMergeWindow(passo["arquivo"].str));
            break;
        case "mesclar_kra":
            mesclar(new KRAMergeWindow(passo["arquivo"].str));
            break;
        case "premultiplicar":
            incPremultTextures(incActivePuppet());
            break;
        case "sangrar":
            incRebleedTextures(); // termina alguns quadros depois
            break;
        case "reparo":
            incAttemptRepairPuppet(incActivePuppet());
            break;
        case "ids":
            incRegenerateNodeIDs(incActivePuppet().root);
            break;
        default:
            r["ok"] = false;
            r["erro"] = "edição desconhecida";
    }
}

/// B05: tamanho e posição da pilha de desfazer.
private void historico(ref JSONValue r) {
    r["acoes"] = incActionHistory().length;
    r["posicao"] = incActionIndex();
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
    // No Windows o std.file.write abre sem compartilhar: se o teste estiver lendo o relatório nesse
    // instante, a gravação falha, e a exceção pararia o editor numa caixa de erro.
    immutable texto = doc.toPrettyString();
    foreach (_; 0 .. 200) {
        try {
            write(saida, texto);
            return;
        } catch (FileException) {
            Thread.sleep(5.msecs);
        }
    }
    write(saida, texto);
}
