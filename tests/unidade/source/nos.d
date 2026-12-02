/*
    Copyright © 2026, InochiVTuber contributors
    Distributed under the 2-Clause BSD License, see LICENSE file.
    SPDX-License-Identifier: BSD-2-Clause

    Q02 — hierarquia de nós usada pelo Creator: eixos de valor, ordem Z, visibilidade herdada,
    posição relativa, reparentar (ação de mover nó), trava na raiz e limites. Os filtros de grupo
    (MeshGroup) e offsetTransform são internos ao pacote e não são testáveis daqui.
*/
module nos;

import geometria : novoNo;
import inochi2d;
import inmath;
import quadro;
import std.format : format;
import std.math : abs, PI;
import std.string : fromStringz;

private vec2 posicaoNoMundo(Node n) {
    auto r = n.transform.matrix * vec4(0, 0, 0, 1);
    return vec2(r.x, r.y);
}

private bool perto(vec2 a, vec2 b, float tol = 1e-4) {
    return abs(a.x - b.x) <= tol && abs(a.y - b.y) <= tol;
}

void eixosDeValor() {
    auto n = novoNo();
    foreach (chave; ["transform.t.y", "transform.t.z", "transform.r.x", "transform.r.y", "transform.r.z"]) {
        exige(n.setValue(chave, 0.25) && n.setValue(chave, 0.5), "aceito: " ~ chave);
        exigePerto(n.getValue(chave), 0.75, 1e-6, "soma: " ~ chave);
    }
    n.setValue("transform.s.y", 2);
    n.setValue("transform.s.y", 1.5);
    exigePerto(n.getValue("transform.s.y"), 3, 1e-6, "escala y multiplica");
    n.beginUpdate();
    n.setValue("transform.t.y", -7);
    n.transformChanged();
    exige(perto(posicaoNoMundo(n), vec2(0, -7)), format("t.y move no mundo: %s", posicaoNoMundo(n)));
    n.setValue("transform.r.z", PI / 2);
    n.transformChanged();
    auto ponta = n.transform.matrix * vec4(1, 0, 0, 1);
    exige(abs(ponta.x) < 1e-5 && abs(abs(ponta.y + 7) - 1) < 1e-5, format("r.z gira 90°: %s", ponta));
}

void ordemZ() {
    auto pai = novoNo();
    auto filho = novoNo(pai);
    pai.zSort = 2;
    filho.zSort = 3;
    exigeIgual(filho.relZSort, 3f, "relZSort");
    exigeIgual(filho.zSortBase, 2f, "a base é o zSort do pai");
    exigeIgual(filho.zSortNoOffset, 5f, "sem deslocamento");
    filho.setValue("zSort", 0.5);
    exigeIgual(filho.zSort(), 5.5f, "deslocamento de parâmetro entra no zSort");
    exigeIgual(filho.zSortNoOffset, 5f, "zSortNoOffset ignora o parâmetro");
    pai.setValue("zSort", 1);
    exigeIgual(filho.zSort(), 6.5f, "o deslocamento do pai propaga");
    pai.beginUpdate();
    exigeIgual(filho.zSort(), 5f, "beginUpdate do pai zera a subárvore");
}

void visibilidadeEIdentidade() {
    auto avo = novoNo();
    auto pai = novoNo(avo);
    auto filho = novoNo(pai);
    exige(filho.renderEnabled, "visível por padrão");
    pai.enabled = false;
    exige(filho.enabled && !filho.renderEnabled, "pai desativado esconde o filho");
    exige(avo.renderEnabled, "o avô continua visível");
    filho.name = "Mão";
    exigeIgual(filho.toString(), "Mão", "toString é o nome");
    exigeIgual(fromStringz(filho.cName()).idup, "Mão", "nome em C termina em zero");
    exigeIgual(filho.typeId, "Node", "tipo");
    filho.forceSetUUID(4242);
    exigeIgual(filho.uuid, 4242u, "forceSetUUID");
    auto outro = novoNo();
    exigeIgual(filho.getIndexInNode(pai), 0, "índice no pai");
    exigeIgual(filho.getIndexInNode(outro), -1, "não é filho de outro nó");
    exigeIgual(filho.getDynamicMatrix(), filho.transform.matrix, "sem grupo, a matriz dinâmica é a normal");
    mat4 unica = mat4.translation(1, 2, 3);
    pai.setOneTimeTransform(&unica);
    exige(pai.getOneTimeTransform() is &unica && filho.getOneTimeTransform() is &unica,
            "transformação única propaga para os filhos");
}

void posicaoRelativa() {
    auto m1 = mat4.translation(10, 0, 0) * mat4.scaling(2, 2, 1);
    auto m2 = mat4.translation(30, 4, 0);
    exigeIgual(Node.getRelativePosition(m1, m2), vec3(10, 2, 0), "m1⁻¹·m2");
    exigeIgual(Node.getRelativePositionInv(m1, m2), vec3(25, 4, 0), "m2·m1⁻¹ (ordem inversa)");

    auto raiz = novoNo();
    auto a = novoNo(raiz);
    a.localTransform.translation = vec3(100, 0, 0);
    auto b = novoNo(raiz);
    b.localTransform = Transform(vec3(50, 20, 0), vec3(0), vec2(2, 2));
    auto filho = novoNo(a);
    filho.localTransform.translation = vec3(10, 0, 0);
    a.zSort = 1;
    b.zSort = 4;
    filho.zSort = 2;
    raiz.transformChanged();
    exige(perto(posicaoNoMundo(filho), vec2(110, 0)), "antes de mover");
    filho.setRelativeTo(b);
    exigeIgual(filho.localTransform.translation, vec3(30, -10, 0), "posição local relativa a B");
    exigeIgual(filho.relZSort, -1f, "zSort relativo a B (3 − 4)");
}

/// Mesmo caminho da ação "mover nó" do Creator (actions/node.d): canReparent e reparent.
void reparentar() {
    auto raiz = novoNo();
    auto a = novoNo(raiz);
    a.localTransform.translation = vec3(100, 0, 0);
    auto b = novoNo(raiz);
    b.localTransform = Transform(vec3(50, 20, 0), vec3(0, 0, PI / 2), vec2(2, 2));
    auto filho = novoNo(a);
    filho.localTransform.translation = vec3(10, 0, 0);
    auto neto = novoNo(filho);
    raiz.transformChanged();
    auto antes = posicaoNoMundo(filho);
    auto netoAntes = posicaoNoMundo(neto);

    exige(!filho.canReparent(neto), "não pode ir para dentro do próprio descendente");
    exige(!filho.canReparent(filho), "não pode ir para dentro de si");
    exige(filho.canReparent(b) && filho.canReparent(null), "pode ir para outro ramo ou para nenhum");

    filho.reparent(b, 0);
    filho.transformChanged();
    exige(filho.parent is b && b.children[0] is filho && a.children.length == 0, "trocou de pai");
    exige(perto(posicaoNoMundo(filho), antes), format("posição no mundo preservada: %s → %s", antes,
            posicaoNoMundo(filho)));
    exige(perto(posicaoNoMundo(neto), netoAntes), "o neto acompanha");
    exigeIgual(filho.getIndexInParent(), 0, "posição pedida entre os irmãos");
    filho.reparent(a, Node.OFFSET_END);
    filho.transformChanged();
    exige(perto(posicaoNoMundo(filho), antes), "voltar ao pai original também preserva a posição");
}

/// Trava na raiz (cadeado do inspetor): o nó deveria ficar no mesmo lugar ao travar.
void travaNaRaiz() {
    auto puppet = new Puppet();
    auto pai = new Node(puppet.root);
    pai.localTransform.translation = vec3(100, 0, 0);
    auto filho = new Node(pai);
    filho.localTransform.translation = vec3(10, 0, 0);
    puppet.root.transformChanged();
    auto antes = posicaoNoMundo(filho);
    filho.lockToRoot = true;
    filho.transformChanged();
    auto travado = posicaoNoMundo(filho);
    observa(format("antes %s; travado %s; translação local %s", antes, travado, filho.localTransform.translation));
    exigeIgual(antes, vec2(110, 0), "posição inicial");
    exigeIgual(travado, vec2(111, 1), "ao travar o nó anda (1, 1) (comportamento atual)");
    pai.localTransform.translation = vec3(300, 0, 0);
    pai.transformChanged();
    exigeIgual(posicaoNoMundo(filho), travado, "travado, o nó não acompanha o pai");
    pai.localTransform.translation = vec3(100, 0, 0);
    pai.transformChanged();
    filho.lockToRoot = false;
    filho.transformChanged();
    exigeIgual(filho.localTransform.translation, vec3(10, 0, 0), "destravar volta à translação local original");
    exigeIgual(posicaoNoMundo(filho), antes, "e à posição original");
}

/// Limites combinados (enquadrar e caixa de seleção no Creator) para nós sem malha.
void limitesCombinados() {
    auto raiz = novoNo();
    auto a = novoNo(raiz);
    a.localTransform.translation = vec3(10, 5, 0);
    auto b = novoNo(raiz);
    b.localTransform.translation = vec3(-3, 20, 0);
    raiz.transformChanged();
    auto limites = raiz.getCombinedBounds();
    observa(format("limites %s; translação no mundo de a = %s", limites, a.transform.translation));
    exigeIgual(limites, vec4(-2, 0, 11, 21), "nós filhos entram deslocados (1, 1) (comportamento atual)");
    exigeIgual(novoNo().getCombinedBounds(), vec4(0, 0, 0, 0), "nó isolado na origem");
}

Caso[] casos() {
    return [
        Caso("NOS-01", "geometria", "eixos_de_valor", Tipo.comportamento, false, &eixosDeValor),
        Caso("NOS-02", "geometria", "ordem_z", Tipo.comportamento, false, &ordemZ),
        Caso("NOS-03", "geometria", "visibilidade_e_identidade", Tipo.comportamento, false, &visibilidadeEIdentidade),
        Caso("NOS-04", "geometria", "posicao_relativa", Tipo.comportamento, false, &posicaoRelativa),
        Caso("NOS-05", "geometria", "reparentar", Tipo.comportamento, false, &reparentar),
        Caso("NOS-06", "geometria", "trava_na_raiz", Tipo.achado, false, &travaNaRaiz,
                "Q02-GEO-TRANSL (consequência): travar na raiz desloca o nó em (1, 1); destravar volta"),
        Caso("NOS-07", "geometria", "limites_combinados", Tipo.achado, false, &limitesCombinados,
                "Q02-GEO-TRANSL (consequência): limites de nós sem malha saem deslocados em (1, 1)"),
    ];
}
