#!/usr/bin/env python3
"""C06 (rascunho): validador de malha (índices, área, winding, triângulos inválidos) e correção.

Regra do que o editor deve recusar ou avisar antes de aplicar uma malha (hoje ele aplica qualquer
coisa, ver docs/c06/validador.json). Serve de oráculo para o validador em D.

Erros (a malha não deve ser aplicada como está):
  contagem_indices    número de índices não é múltiplo de 3
  indice_fora         índice aponta para vértice que não existe
  acima_do_limite     mais de 65.535 vértices (índice de 16 bits do formato)
  degenerado          triângulo com área ~0 (vértice repetido ou três pontos em linha)
  sobreposicao        dois triângulos se cobrem (arestas que se cruzam ou vértice dentro de outro)
  aresta_nao_manifold aresta usada por mais de 2 triângulos
Avisos (aplica, mas mostra):
  winding_misto       triângulos em sentidos diferentes (o editor vira todos, então é só aviso)
  triangulo_repetido  o mesmo triângulo duas vezes
  vertice_solto       vértice sem triângulo (ocupa chave de deformação à toa)
  vertices_iguais     dois vértices na mesma posição

`corrigir` resolve o que dá sem decidir pelo usuário: vira o winding, tira degenerados e repetidos
e tira vértices soltos, devolvendo o mapa antigo -> novo para remapear as deformações.
Sobreposição e aresta não manifold ficam para o usuário (ou para gerar de novo).

Uso:
  python tools/c06_malha.py check
  python tools/c06_malha.py validar malha.json      ({"vertices": [[x, y], ...], "indices": [...]})
SPDX-License-Identifier: BSD-2-Clause
"""
from __future__ import annotations

import argparse
import json
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
DOC = ROOT / "docs/c06/validador.json"
sys.path.insert(0, str(ROOT / "tools"))
import b05_desfazer  # noqa: E402

LIMITE = 65535
AREA_MIN = 1e-6
ERROS = ("contagem_indices", "indice_fora", "acima_do_limite", "degenerado", "sobreposicao", "aresta_nao_manifold")
AVISOS = ("winding_misto", "triangulo_repetido", "vertice_solto", "vertices_iguais")


def area2(a, b, c) -> float:
    return (b[0] - a[0]) * (c[1] - a[1]) - (b[1] - a[1]) * (c[0] - a[0])


def _cruza(a, b, c, d) -> bool:
    def s(v):
        return (v > 1e-12) - (v < -1e-12)
    return (s(area2(a, b, c)) * s(area2(a, b, d)) < 0 and s(area2(c, d, a)) * s(area2(c, d, b)) < 0)


def _dentro(p, t) -> bool:
    """p estritamente dentro do triângulo t (nem na aresta)."""
    a, b, c = t
    s1, s2, s3 = area2(a, b, p), area2(b, c, p), area2(c, a, p)
    return (s1 > 1e-12 and s2 > 1e-12 and s3 > 1e-12) or (s1 < -1e-12 and s2 < -1e-12 and s3 < -1e-12)


def validar(vertices: list, indices: list[int], limite: int = LIMITE) -> dict:
    prob: dict[str, list] = {k: [] for k in ERROS + AVISOS}
    n = len(vertices)
    if len(indices) % 3:
        prob["contagem_indices"].append(len(indices))
    if n > limite:
        prob["acima_do_limite"].append(n)
    tris = []
    for t in range(len(indices) // 3):
        tri = indices[3 * t:3 * t + 3]
        if any(not 0 <= i < n for i in tri):
            prob["indice_fora"].append(t)
            continue
        tris.append((t, tri))
    vistos, arestas, sentido = {}, {}, {1: 0, -1: 0}
    validos = []
    for t, (a, b, c) in tris:
        ar = area2(vertices[a], vertices[b], vertices[c])
        if abs(ar) <= AREA_MIN or len({a, b, c}) < 3:
            prob["degenerado"].append(t)
            continue
        sentido[1 if ar > 0 else -1] += 1
        chave = frozenset((a, b, c))
        if chave in vistos:
            prob["triangulo_repetido"].append(t)
            continue
        vistos[chave] = t
        validos.append((t, (a, b, c)))
        for p, q in ((a, b), (b, c), (c, a)):
            arestas.setdefault(frozenset((p, q)), []).append(t)
    if sentido[1] and sentido[-1]:
        prob["winding_misto"].append(min(sentido.values()))
    prob["aresta_nao_manifold"] = sorted(sorted(e) for e, ts in arestas.items() if len(ts) > 2)
    # sobreposição: caixa primeiro, depois arestas cruzadas ou vértice dentro do outro
    caixas = []
    for t, (a, b, c) in validos:
        xs = [vertices[i][0] for i in (a, b, c)]
        ys = [vertices[i][1] for i in (a, b, c)]
        caixas.append((min(xs), max(xs), min(ys), max(ys)))
    for i in range(len(validos)):
        ti, vi = validos[i]
        pi = [vertices[k] for k in vi]
        for j in range(i + 1, len(validos)):
            cj = caixas[j]
            ci = caixas[i]
            if ci[1] <= cj[0] or cj[1] <= ci[0] or ci[3] <= cj[2] or cj[3] <= ci[2]:
                continue
            tj, vj = validos[j]
            pj = [vertices[k] for k in vj]
            cruz = any(_cruza(pi[x], pi[(x + 1) % 3], pj[y], pj[(y + 1) % 3]) for x in range(3) for y in range(3))
            dentro = any(_dentro(vertices[k], pj) for k in vi if k not in vj) or \
                any(_dentro(vertices[k], pi) for k in vj if k not in vi)
            if cruz or dentro or set(vi) == set(vj):
                prob["sobreposicao"].append([ti, tj])
    usados = {i for _, tri in tris for i in tri}
    prob["vertice_solto"] = [i for i in range(n) if i not in usados]
    pos: dict[tuple, int] = {}
    for i, v in enumerate(vertices):
        k = (round(v[0], 6), round(v[1], 6))
        if k in pos:
            prob["vertices_iguais"].append([pos[k], i])
        else:
            pos[k] = i
    erros = {k: v for k, v in prob.items() if k in ERROS and v}
    avisos = {k: v for k, v in prob.items() if k in AVISOS and v}
    return {"valida": not erros, "erros": erros, "avisos": avisos,
            "vertices": n, "triangulos": len(indices) // 3}


def corrigir(vertices: list, indices: list[int]) -> dict:
    """Vira o winding (anti-horário com y para cima, como o fixWinding), tira degenerados,
    repetidos e vértices soltos. Devolve o mapa antigo -> novo (None = vértice saiu)."""
    n = len(vertices)
    novos, vistos = [], set()
    for t in range(len(indices) // 3):
        a, b, c = indices[3 * t:3 * t + 3]
        if not all(0 <= i < n for i in (a, b, c)):
            continue
        ar = area2(vertices[a], vertices[b], vertices[c])
        if abs(ar) <= AREA_MIN or len({a, b, c}) < 3 or frozenset((a, b, c)) in vistos:
            continue
        vistos.add(frozenset((a, b, c)))
        novos.append((a, c, b) if ar < 0 else (a, b, c))
    usados = sorted({i for tri in novos for i in tri})
    mapa = {old: new for new, old in enumerate(usados)}
    return {
        "vertices": [vertices[i] for i in usados],
        "indices": [mapa[i] for tri in novos for i in tri],
        "mapa": [mapa.get(i) for i in range(n)],
    }


def conferir(doc: dict) -> list[str]:
    erros = b05_desfazer.conferir(doc)
    regras = doc.get("regras", {})
    if set(regras.get("erros", [])) != set(ERROS) or set(regras.get("avisos", [])) != set(AVISOS):
        erros.append("regras: lista de erros/avisos difere do validador (tools/c06_malha.py)")
    return erros


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    sub = ap.add_subparsers(dest="cmd", required=True)
    sub.add_parser("check")
    v = sub.add_parser("validar")
    v.add_argument("malha")
    a = ap.parse_args(argv)
    if a.cmd == "check":
        doc = json.loads(DOC.read_text(encoding="utf-8"))
        erros = conferir(doc)
        alta = sum(g["prioridade"] == "alta" for g in doc["lacunas"])
        print(json.dumps({"etapa": "C06", "lacunas": len(doc["lacunas"]), "alta": alta, "erros": erros}, ensure_ascii=False))
        return 1 if erros else 0
    m = json.loads(Path(a.malha).read_text(encoding="utf-8"))
    r = validar(m["vertices"], m["indices"])
    print(json.dumps(r, ensure_ascii=False))
    return 0 if r["valida"] else 1


if __name__ == "__main__":
    sys.exit(main())
