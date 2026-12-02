/*
    Copyright © 2026, InochiVTuber contributors
    Distributed under the 2-Clause BSD License, see LICENSE file.
    SPDX-License-Identifier: BSD-2-Clause

    Q02 — geometria: triângulos, MeshData, Transform e hierarquia de nós do SDK fixado.
*/
module geometria;

import inochi2d;
import inochi2d.math.triangle;
import inmath;
import quadro;
import std.format : format;
import std.math : abs, isNaN, PI, sqrt;

private vec2[3] triangulo = [vec2(0, 0), vec2(1, 0), vec2(0, 1)];

private MeshData quadrado() {
    MeshData m;
    m.add(vec2(0, 0), vec2(0, 0));
    m.add(vec2(10, 0), vec2(1, 0));
    m.add(vec2(10, 10), vec2(1, 1));
    m.add(vec2(0, 10), vec2(0, 1));
    m.indices = [0, 1, 2, 0, 2, 3];
    return m;
}

/// Construtor público de Node (o sem argumentos é protegido).
Node novoNo(Node pai = null) {
    return new Node(pai);
}

private vec2 aplica(mat4 m, vec2 p) {
    auto r = m * vec4(p.x, p.y, 0, 1);
    return vec2(r.x, r.y);
}

void pontoNoTriangulo() {
    exige(isPointInTriangle(vec2(0.25, 0.25), triangulo), "ponto interno");
    exige(!isPointInTriangle(vec2(1, 1), triangulo), "ponto externo");
    exige(isPointInTriangle(vec2(0.5, 0), triangulo), "ponto na aresta conta como dentro");
    exige(isPointInTriangle(vec2(0, 0), triangulo), "vértice conta como dentro");
    // Ordem dos vértices (horária) não muda o resultado.
    vec2[3] horario = [vec2(0, 0), vec2(0, 1), vec2(1, 0)];
    exige(isPointInTriangle(vec2(0.25, 0.25), horario), "triângulo horário");
    vec2[3] degenerado = [vec2(0, 0), vec2(1, 0), vec2(2, 0)];
    exige(isPointInTriangle(vec2(0.5, 0), degenerado), "triângulo degenerado: ponto na reta");
    exige(!isPointInTriangle(vec2(0.5, 1), degenerado), "triângulo degenerado: ponto fora da reta");
}

void trianguloQueContem() {
    auto m = quadrado();
    exigeIgual(findSurroundingTriangle(vec2(8, 2), m), [0, 1, 2], "primeiro triângulo");
    exigeIgual(findSurroundingTriangle(vec2(2, 8), m), [0, 2, 3], "segundo triângulo");
    exige(findSurroundingTriangle(vec2(20, 20), m) is null, "ponto fora da malha");
    MeshData vazia;
    exige(findSurroundingTriangle(vec2(0, 0), vazia) is null, "malha vazia");
}

void coordenadasNoTriangulo() {
    MeshData m;
    m.vertices = [vec2(0, 0), vec2(10, 0), vec2(0, 10)];
    m.indices = [0, 1, 2];
    int[] tri = [0, 1, 2];
    // Eixos ortogonais: projeção direta.
    auto r = calcOffsetInTriangleCoords(vec2(3, 4), m, tri);
    exigePerto(r.x, 3, 1e-5, "x ortogonal");
    exigePerto(r.y, 4, 1e-5, "y ortogonal");
    exigeIgual(calcOffsetInTriangleCoords(vec2(0, 0), m, tri), vec2(0, 0), "no vértice");
    // Eixos oblíquos: o resultado recompõe o ponto como combinação dos eixos unitários.
    m.vertices = [vec2(0, 0), vec2(10, 0), vec2(5, 10)];
    tri = [0, 1, 2];
    auto p = vec2(4, 3);
    auto o = calcOffsetInTriangleCoords(p, m, tri);
    auto origem = m.vertices[tri[0]];
    auto e0 = (m.vertices[tri[1]] - origem).normalized;
    auto e1 = (m.vertices[tri[2]] - origem).normalized;
    auto recomposto = origem + e0 * o.x + e1 * o.y;
    exigePerto(recomposto.x, p.x, 1e-3, "recompõe x");
    exigePerto(recomposto.y, p.y, 1e-3, "recompõe y");
    // O vértice mais próximo do ponto passa para a primeira posição.
    tri = [1, 2, 0];
    calcOffsetInTriangleCoords(vec2(1, 1), m, tri);
    exigeIgual(tri[0], 0, "vértice mais próximo primeiro");
}

void malhaBasica() {
    MeshData m;
    exige(!m.isReady && !m.canTriangulate, "malha vazia não está pronta");
    m.add(vec2(0, 0), vec2(0, 0));
    m.add(vec2(1, 0), vec2(1, 0));
    m.add(vec2(0, 1), vec2(0, 1));
    exigeIgual(m.find(vec2(1, 0)), 1, "find existente");
    exigeIgual(m.find(vec2(5, 5)), -1, "find inexistente");
    m.connect(0, 1);
    exige(!m.isReady, "2 índices não formam triângulo");
    m.connect(2, 0);
    exige(!m.isReady, "4 índices não formam triângulos");
    m.clearConnections();
    m.indices = [0, 1, 2];
    exige(m.isReady && m.canTriangulate, "3 índices formam um triângulo");
    exigeIgual(m.connectionsAtPoint(cast(ushort) 0), 1, "conexões do vértice 0");
    exigeIgual(m.connectionsAtPoint(vec2(0, 1)), 1, "conexões por posição");
    exigeIgual(m.connectionsAtPoint(vec2(9, 9)), 0, "posição inexistente");
}

void corrigeSentido() {
    MeshData m;
    m.vertices = [vec2(0, 0), vec2(0, 1), vec2(1, 0), vec2(2, 0), vec2(3, 0), vec2(2, 1)];
    m.indices = [0, 1, 2, 3, 4, 5]; // primeiro horário, segundo anti-horário
    m.fixWinding();
    exigeIgual(m.indices, cast(ushort[])[0, 2, 1, 3, 4, 5], "só o horário é invertido");
    foreach (j; 0 .. m.indices.length / 3) {
        auto a = m.vertices[m.indices[j * 3]], b = m.vertices[m.indices[j * 3 + 1]],
            c = m.vertices[m.indices[j * 3 + 2]];
        exige(cross(vec3(b - a, 0), vec3(c - a, 0)).z >= 0, format("triângulo %s ainda horário", j));
    }
    MeshData incompleta;
    incompleta.vertices = [vec2(0, 0), vec2(0, 1)];
    incompleta.indices = [0, 1];
    incompleta.fixWinding();
    exigeIgual(incompleta.indices, cast(ushort[])[0, 1], "malha não pronta fica intacta");
}

void copiaIndependente() {
    auto m = quadrado();
    m.origin = vec2(5, 5);
    auto c = m.copy();
    c.vertices[0] = vec2(-1, -1);
    c.indices[0] = 3;
    c.uvs[0] = vec2(9, 9);
    exigeIgual(m.vertices[0], vec2(0, 0), "vértices independentes");
    exigeIgual(m.indices[0], 0, "índices independentes");
    exigeIgual(m.uvs[0], vec2(0, 0), "UVs independentes");
    exigeIgual(c.origin, vec2(5, 5), "origem copiada");
}

/// Achado Q02-GEO-COPIA: copy() reaproveita a memória de gridAxes (gridAxes[] não duplica).
void copiaCompartilhaGrade() {
    MeshData m;
    m.gridAxes = [[0f, 5, 10], [0f, 5, 10]];
    auto c = m.copy();
    c.gridAxes[0][1] = 99;
    exigeIgual(m.gridAxes[0][1], 99f, "alterar a grade da cópia altera o original (comportamento atual)");
}

void gradeDetectaEReconstroi() {
    MeshData m;
    m.gridAxes = [[0f, 10, 20], [0f, 10, 20]];
    exige(m.isGrid, "3×3 eixos é grade");
    exige(m.regenerateGrid(), "regenera");
    exigeIgual(m.vertices.length, 9, "vértices da grade");
    exigeIgual(m.indices.length, 2 * 2 * 6, "dois triângulos por célula");
    exige(!m.clearGridIsDirty(), "grade coerente não é limpa");
    m.vertices[4] = vec2(11, 11);
    exige(m.clearGridIsDirty(), "vértice movido invalida a grade");
    exige(m.gridAxes[0].length == 0 && !m.isGrid, "eixos limpos");
    MeshData pouca;
    pouca.gridAxes = [[0f], [0f, 1]];
    exige(!pouca.regenerateGrid(), "menos de 2 pontos por eixo não regenera");
}

/// Achado Q02-GEO-UV: regenerateGrid divide x pela altura e y pela largura (eixos trocados).
void gradeUvTrocada() {
    MeshData m;
    m.gridAxes = [[0f, 5, 10], [0f, 50, 100]]; // altura 10 (eixo 0 = y), largura 100 (eixo 1 = x)
    m.regenerateGrid();
    auto ultimo = m.uvs[$ - 1]; // vértice (100, 10)
    observa(format("UV do canto (100,10) = (%.2f, %.2f); o correto seria (1, 1)", ultimo.x, ultimo.y));
    exigePerto(ultimo.x, 10, 1e-5, "u = 100 / 10 (comportamento atual)");
    exigePerto(ultimo.y, 0.1, 1e-5, "v = 10 / 100 (comportamento atual)");
    MeshData q;
    q.gridAxes = [[0f, 5, 10], [0f, 5, 10]];
    q.regenerateGrid();
    exigeIgual(q.uvs[$ - 1], vec2(1, 1), "grade quadrada não é afetada");
}

void transformacaoBasica() {
    auto t = Transform(vec3(10, 20, 0), vec3(0, 0, PI / 2), vec2(2, 2));
    t.update();
    auto p = aplica(t.matrix, vec2(1, 0)) - vec2(10, 20);
    exigePerto(p.length, 2, 1e-5, "escala 2 preserva proporção");
    exigePerto(p.x, 0, 1e-5, "90° leva o eixo x para o eixo y");
    observa(format("rotação de +90° em z leva (1,0) para (%.3f, %.3f)", p.x / 2, p.y / 2));
    auto s = Transform(vec3(0), vec3(0), vec2(3, 1));
    s.update();
    exigeIgual(aplica(s.matrix, vec2(1, 1)), vec2(3, 1), "escala não uniforme");
    t.clear();
    exige(t.translation == vec3(0) && t.rotation == vec3(0) && t.scale == vec2(1, 1), "clear");
    auto a = Transform(vec3(1, 2, 3), vec3(0.1, 0, 0), vec2(2, 3));
    auto b = Transform(vec3(4, 5, 6), vec3(0.2, 0, 0), vec2(5, 7));
    auto c = a.calcOffset(b);
    exige(c.translation == vec3(5, 7, 9) && c.scale == vec2(10, 21), "calcOffset soma e multiplica");
    exigePerto(c.rotation.x, 0.3, 1e-6, "calcOffset soma rotação");
}

void composicaoDeTransformacoes() {
    auto pai = Transform(vec3(100, 0, 0), vec3(0), vec2(2, 2));
    auto filho = Transform(vec3(10, 0, 0));
    pai.update();
    filho.update();
    auto mundo = filho * pai;
    exigeIgual(aplica(mundo.matrix, vec2(0, 0)), vec2(120, 0), "origem do filho no mundo");
    exigeIgual(mundo.scale, vec2(2, 2), "escala composta");
}

/// Achado Q02-GEO-TRANSL: após "*", translation = matriz × (1,1,1,1), não a origem.
void composicaoTranslacao() {
    auto pai = Transform(vec3(10, 0, 0));
    auto filho = Transform(vec3(5, 0, 0));
    pai.update();
    filho.update();
    auto mundo = filho * pai;
    observa(format("translation composta = %s; a origem real é (15, 0, 0)", mundo.translation));
    exigeIgual(mundo.translation, vec3(16, 1, 1), "translação deslocada em (1,1,1) (comportamento atual)");
}

void hierarquiaDeNos() {
    auto raiz = novoNo();
    auto pai = novoNo(raiz);
    pai.localTransform = Transform(vec3(100, 0, 0), vec3(0), vec2(2, 2));
    auto filho = novoNo(pai);
    filho.localTransform.translation = vec3(10, 0, 0);
    exigeIgual(aplica(filho.transform.matrix, vec2(0, 0)), vec2(120, 0), "posição no mundo");
    exigeIgual(raiz.depth, 1, "a profundidade conta o próprio nó");
    exigeIgual(filho.depth, 3, "profundidade");
    exigeIgual(filho.parent is pai, true, "pai");
    exigeIgual(pai.children.length, 1, "filhos");
    filho.name = "Olho";
    pai.name = "Rosto";
    raiz.name = "Raiz";
    observa("caminho: " ~ filho.getNodePath());
    exigeIgual(filho.getNodePath(), "/Raiz/Rosto/Olho", "caminho do nó");
    // Translação do filho pela hierarquia: também sofre o achado Q02-GEO-TRANSL.
    observa(format("transform.translation do filho = %s", filho.transform.translation));
}

/// Achado Q02-GEO-CAMINHO: getNodePath() guarda o caminho na primeira chamada e não o refaz.
void caminhoEmCache() {
    auto raiz = novoNo();
    auto filho = novoNo(raiz);
    raiz.name = "Raiz";
    filho.name = "Olho";
    exigeIgual(filho.getNodePath(), "/Raiz/Olho", "primeiro caminho");
    filho.name = "OlhoEsquerdo";
    exigeIgual(filho.getNodePath(), "/Raiz/Olho", "renomeado, o caminho continua o antigo (comportamento atual)");
}

void insercaoEOrdem() {
    auto raiz = novoNo();
    auto a = novoNo(raiz), b = novoNo(raiz), c = novoNo();
    a.name = "a";
    b.name = "b";
    c.name = "c";
    c.insertInto(raiz, 1);
    exigeIgual([raiz.children[0].name, raiz.children[1].name, raiz.children[2].name], ["a", "c", "b"],
            "inserção no meio");
    exigeIgual(c.getIndexInParent(), 1, "índice no pai");
    b.insertInto(raiz, Node.OFFSET_START);
    exigeIgual(raiz.children[0].name, "b", "inserção no início");
    a.insertInto(raiz, Node.OFFSET_END);
    exigeIgual(raiz.children[$ - 1].name, "a", "inserção no fim");
    raiz.clearChildren();
    exigeIgual(raiz.children.length, 0, "clearChildren");
}

void valoresDeTransformacao() {
    auto n = novoNo();
    exige(n.setValue("transform.t.x", 5) && n.setValue("transform.t.x", 3), "t.x aceito");
    exigeIgual(n.getValue("transform.t.x"), 8f, "translação soma");
    // 2 e 4: o produto (8) difere da soma com o padrão 1 (7), para a mutação U04 ser vista.
    n.setValue("transform.s.x", 2);
    n.setValue("transform.s.x", 4);
    exigeIgual(n.getValue("transform.s.x"), 8f, "escala multiplica");
    n.setValue("transform.r.z", 0.5);
    n.setValue("zSort", 2);
    exigeIgual(n.getValue("zSort"), 2f, "zSort soma");
    exige(!n.setValue("inexistente", 1), "chave desconhecida recusada");
    exigeIgual(n.getValue("inexistente"), 0f, "chave desconhecida lê 0");
    exigeIgual(aplica(n.transform.matrix, vec2(0, 0)).x, 8f, "deslocamento entra na posição");
    n.beginUpdate();
    exige(n.getValue("transform.t.x") == 0 && n.getValue("transform.s.x") == 1 && n.getValue("zSort") == 0,
            "beginUpdate zera deslocamentos");
    foreach (chave; ["zSort", "transform.t.x", "transform.t.y", "transform.t.z", "transform.r.x",
            "transform.r.y", "transform.r.z", "transform.s.x", "transform.s.y"])
        exige(n.hasParam(chave), "hasParam " ~ chave);
    exigeIgual(n.getDefaultValue("transform.s.y"), 1f, "padrão de escala");
    exigeIgual(n.getDefaultValue("transform.t.y"), 0f, "padrão de translação");
    exige(isNaN(n.getDefaultValue("outra")), "padrão desconhecido é NaN");
}

void espelhamentoDeValores() {
    auto n = novoNo();
    exigeIgual(n.scaleValue("transform.t.x", 4, -1, -1), -4f, "eixo -1 aplica sinal");
    exigeIgual(n.scaleValue("transform.t.x", 4, 0, -1), -4f, "t.x espelha no eixo 0");
    exigeIgual(n.scaleValue("transform.t.x", 4, 1, -1), 4f, "t.x não espelha no eixo 1");
    exigeIgual(n.scaleValue("transform.t.y", 4, 1, -1), -4f, "t.y espelha no eixo 1");
    exigeIgual(n.scaleValue("transform.r.z", 4, 1, -1), -4f, "r.z espelha sempre");
    exigeIgual(n.scaleValue("transform.r.y", 4, 0, -1), -4f, "r.y espelha no eixo 0");
    exigeIgual(n.scaleValue("transform.r.x", 4, 1, -1), -4f, "r.x espelha no eixo 1");
    exigeIgual(n.scaleValue("transform.s.x", 4, 0, -2), 8f, "escala usa só a magnitude");
}

Caso[] casos() {
    return [
        Caso("GEO-01", "geometria", "ponto_no_triangulo", Tipo.comportamento, false, &pontoNoTriangulo),
        Caso("GEO-02", "geometria", "triangulo_que_contem", Tipo.comportamento, false, &trianguloQueContem),
        Caso("GEO-03", "geometria", "coordenadas_no_triangulo", Tipo.comportamento, false, &coordenadasNoTriangulo),
        Caso("GEO-04", "geometria", "malha_basica", Tipo.comportamento, false, &malhaBasica),
        Caso("GEO-05", "geometria", "corrige_sentido", Tipo.comportamento, false, &corrigeSentido),
        Caso("GEO-06", "geometria", "copia_independente", Tipo.comportamento, false, &copiaIndependente),
        Caso("GEO-07", "geometria", "copia_compartilha_grade", Tipo.achado, false, &copiaCompartilhaGrade,
                "Q02-GEO-COPIA: MeshData.copy() não duplica gridAxes"),
        Caso("GEO-08", "geometria", "grade_detecta_e_reconstroi", Tipo.comportamento, false, &gradeDetectaEReconstroi),
        Caso("GEO-09", "geometria", "grade_uv_trocada", Tipo.achado, false, &gradeUvTrocada,
                "Q02-GEO-UV: regenerateGrid troca largura e altura nas UVs (ferramenta de grade do Creator)"),
        Caso("GEO-10", "geometria", "transformacao_basica", Tipo.comportamento, false, &transformacaoBasica),
        Caso("GEO-11", "geometria", "composicao_de_transformacoes", Tipo.comportamento, false, &composicaoDeTransformacoes),
        Caso("GEO-12", "geometria", "composicao_translacao", Tipo.achado, false, &composicaoTranslacao,
                "Q02-GEO-TRANSL: Transform * Transform grava translation = M·(1,1,1,1)"),
        Caso("GEO-13", "geometria", "hierarquia_de_nos", Tipo.comportamento, false, &hierarquiaDeNos),
        Caso("GEO-17", "geometria", "caminho_em_cache", Tipo.achado, false, &caminhoEmCache,
                "Q02-GEO-CAMINHO: getNodePath() não reflete renomeação"),
        Caso("GEO-14", "geometria", "insercao_e_ordem", Tipo.comportamento, false, &insercaoEOrdem),
        Caso("GEO-15", "geometria", "valores_de_transformacao", Tipo.comportamento, false, &valoresDeTransformacao),
        Caso("GEO-16", "geometria", "espelhamento_de_valores", Tipo.comportamento, false, &espelhamentoDeValores),
    ];
}
