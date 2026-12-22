#!/usr/bin/env python3
"""C03 (rascunho): extrair contornos do alfa, com ilhas, buracos e simplificação.

A P04 escolheu o pipeline (marching squares, filtro de área, margem e Douglas-Peucker do Clipper2,
em C++). Este arquivo é o **oráculo de topologia** para a integração no editor: uma versão curta em
Python, sem dependências, que diz quantas ilhas e buracos uma imagem tem, quem está dentro de quem
e a área de cada anel. O shim em C++ da C03 tem de concordar com ele nas contagens e na hierarquia;
a geometria exata (margem, interseção) continua sendo a do pipeline da P04.

Passos: máscara (alfa >= limiar) -> bordas entre pixel opaco e transparente, orientadas com o opaco
à esquerda -> anéis (pixels na diagonal ficam unidos, como na P04) -> filtro de área ->
Douglas-Peucker -> externo/buraco pelo sinal da área -> pai de cada anel.

Uso:
  python tools/c03_contornos.py check            (lista de lacunas bate com o código)
  python tools/c03_contornos.py extrair img.png [--limiar 15] [--area-min 4] [--eps 1]
SPDX-License-Identifier: BSD-2-Clause
"""
from __future__ import annotations

import argparse
import json
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
DOC = ROOT / "docs/c03/contornos.json"
sys.path.insert(0, str(ROOT / "tools"))
import b05_desfazer  # noqa: E402

Ponto = tuple[int, int]
# direções em coordenadas de imagem (y para baixo): direita, baixo, esquerda, cima
DIRS = [(1, 0), (0, 1), (-1, 0), (0, -1)]


def bordas(m: list[list[bool]]) -> dict[Ponto, list[int]]:
    """Arestas de fronteira saindo de cada canto de pixel, com o opaco à esquerda de quem anda.

    Com y para baixo, "à esquerda" de quem anda para a direita é o pixel de cima. Assim o contorno
    externo gira no sentido anti-horário na tela (área com sinal negativo) e o buraco no horário.
    """
    h, w = len(m), len(m[0])

    def op(x, y):
        return 0 <= x < w and 0 <= y < h and m[y][x]

    saidas: dict[Ponto, list[int]] = {}
    for y in range(h):
        for x in range(w):
            if not m[y][x]:
                continue
            if not op(x, y + 1):   # lado de baixo, anda para a direita? o opaco fica em cima = esquerda
                saidas.setdefault((x, y + 1), []).append(0)
            if not op(x + 1, y):   # lado direito, anda para cima
                saidas.setdefault((x + 1, y + 1), []).append(3)
            if not op(x, y - 1):   # lado de cima, anda para a esquerda
                saidas.setdefault((x + 1, y), []).append(2)
            if not op(x - 1, y):   # lado esquerdo, anda para baixo
                saidas.setdefault((x, y), []).append(1)
    return saidas


def aneis(m: list[list[bool]]) -> list[list[Ponto]]:
    saidas = bordas(m)
    resultado = []
    # todo anel tem um canto comum (uma saída só, nunca uma sela): começa nele, e a volta fecha
    # quando chega de novo nele
    comuns = [q for q, l in saidas.items() if len(l) == 1]
    for inicio in comuns:
        if inicio not in saidas:
            continue
        p, d = inicio, saidas[inicio][0]
        anel = []
        while True:
            lst = saidas[p]
            if len(lst) > 1:
                # sela (dois pixels opacos só na diagonal): virar à direita mantém os dois juntos
                for nd in ((d + 1) % 4, d, (d + 3) % 4):
                    if nd in lst:
                        d = nd
                        break
            lst.remove(d)
            if not lst:
                del saidas[p]
            anel.append(p)
            p = (p[0] + DIRS[d][0], p[1] + DIRS[d][1])
            if p == inicio:
                break
            d = saidas[p][0] if len(saidas[p]) == 1 else d
        resultado.append(tirar_colineares(anel))
    return resultado


def tirar_colineares(anel: list[Ponto]) -> list[Ponto]:
    n, out = len(anel), []
    for i in range(n):
        a, b, c = anel[i - 1], anel[i], anel[(i + 1) % n]
        if (b[0] - a[0]) * (c[1] - b[1]) - (b[1] - a[1]) * (c[0] - b[0]) != 0:
            out.append(b)
    return out


def area(anel) -> float:
    return sum(anel[i - 1][0] * anel[i][1] - anel[i][0] * anel[i - 1][1] for i in range(len(anel))) / 2


def dist_seg(p, a, b) -> float:
    ax, ay, bx, by = *a, *b
    dx, dy = bx - ax, by - ay
    if dx == dy == 0:
        return ((p[0] - ax) ** 2 + (p[1] - ay) ** 2) ** 0.5
    t = max(0.0, min(1.0, ((p[0] - ax) * dx + (p[1] - ay) * dy) / (dx * dx + dy * dy)))
    return ((p[0] - ax - t * dx) ** 2 + (p[1] - ay - t * dy) ** 2) ** 0.5


def douglas_peucker(pts, eps):
    if len(pts) < 3:
        return pts
    i, dmax = max(((i, dist_seg(pts[i], pts[0], pts[-1])) for i in range(1, len(pts) - 1)), key=lambda t: t[1])
    if dmax <= eps:
        return [pts[0], pts[-1]]
    return douglas_peucker(pts[:i + 1], eps)[:-1] + douglas_peucker(pts[i:], eps)


def simplificar(anel, eps):
    """Douglas-Peucker num anel fechado: corta no ponto mais longe do primeiro."""
    if eps <= 0 or len(anel) <= 4:
        return anel
    k = max(range(len(anel)), key=lambda i: (anel[i][0] - anel[0][0]) ** 2 + (anel[i][1] - anel[0][1]) ** 2)
    a = douglas_peucker(anel[:k + 1], eps)
    b = douglas_peucker(anel[k:] + [anel[0]], eps)
    s = a[:-1] + b[:-1]
    return s if len(s) >= 3 else anel


def dentro(p, anel) -> bool:
    x, y = p
    c = False
    for i in range(len(anel)):
        (x1, y1), (x2, y2) = anel[i - 1], anel[i]
        if (y1 > y) != (y2 > y) and x < x1 + (y - y1) * (x2 - x1) / (y2 - y1):
            c = not c
    return c


def _cruza(a, b, c, d) -> bool:
    def o(p, q, r):
        v = (q[0] - p[0]) * (r[1] - p[1]) - (q[1] - p[1]) * (r[0] - p[0])
        return (v > 0) - (v < 0)
    return o(a, b, c) * o(a, b, d) < 0 and o(c, d, a) * o(c, d, b) < 0


def autointersecoes(anel) -> int:
    """Arestas não vizinhas que se cruzam (a simplificação não pode criar nenhuma)."""
    n, k = len(anel), 0
    for i in range(n):
        for j in range(i + 2, n):
            if i == 0 and j == n - 1:
                continue
            k += _cruza(anel[i], anel[(i + 1) % n], anel[j], anel[(j + 1) % n])
    return k


def extrair(alfa: list[list[int]], limiar: int = 15, area_min: float = 4, eps: float = 1.0) -> dict:
    m = [[a >= limiar for a in linha] for linha in alfa]
    todos = aneis(m)
    brutos = [a for a in todos if abs(area(a)) >= area_min]
    descartados = len(todos) - len(brutos)
    itens = []
    for a in brutos:
        ar = area(a)
        itens.append({"tipo": "externo" if ar < 0 else "buraco", "area": abs(ar), "bruto": a,
                      "pontos": simplificar(a, eps)})
    # pai = menor anel que contém um ponto do anel (meio de uma aresta, para não cair num canto)
    for i, it in enumerate(itens):
        a = it["bruto"]
        teste = ((a[0][0] + a[1][0]) / 2 + 0.25, (a[0][1] + a[1][1]) / 2 + 0.25)
        pais = [j for j, o in enumerate(itens) if j != i and o["area"] > it["area"] and dentro(teste, o["bruto"])]
        it["pai"] = min(pais, key=lambda j: itens[j]["area"]) if pais else None
    for it in itens:
        nivel, p = 0, it["pai"]
        while p is not None:
            nivel, p = nivel + 1, itens[p]["pai"]
        it["nivel"] = nivel
    saida = [{"tipo": it["tipo"], "area": it["area"], "pai": it["pai"], "nivel": it["nivel"],
              "pontos_brutos": len(it["bruto"]), "autointersecoes": autointersecoes(it["pontos"]),
              "pontos": [list(p) for p in it["pontos"]]} for it in itens]
    return {
        "ilhas": sum(it["tipo"] == "externo" for it in itens),
        "buracos": sum(it["tipo"] == "buraco" for it in itens),
        "descartados_por_area": descartados,
        "aneis": saida,
        "parametros": {"limiar": limiar, "area_min": area_min, "eps": eps},
    }


def conferir(doc: dict) -> list[str]:
    erros = b05_desfazer.conferir(doc)
    for campo in ("contrato_shim", "predefinicoes"):
        if not doc.get(campo):
            erros.append(f"sem {campo}")
    for nome, p in (doc.get("predefinicoes") or {}).items():
        if not (0 < p.get("eps_px", 0) <= p.get("margem_px", 0)):
            erros.append(f"predefinição {nome}: precisa 0 < eps_px <= margem_px (regra da P04)")
    return erros


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    sub = ap.add_subparsers(dest="cmd", required=True)
    sub.add_parser("check")
    e = sub.add_parser("extrair")
    e.add_argument("imagem"); e.add_argument("--limiar", type=int, default=15)
    e.add_argument("--area-min", type=float, default=4); e.add_argument("--eps", type=float, default=1.0)
    a = ap.parse_args(argv)
    if a.cmd == "check":
        doc = json.loads(DOC.read_text(encoding="utf-8"))
        erros = conferir(doc)
        alta = sum(g["prioridade"] == "alta" for g in doc["lacunas"])
        print(json.dumps({"etapa": "C03", "lacunas": len(doc["lacunas"]), "alta": alta, "erros": erros}, ensure_ascii=False))
        return 1 if erros else 0
    import c01_texturas
    r = extrair(c01_texturas.ler_alfa(a.imagem), a.limiar, a.area_min, a.eps)
    for an in r["aneis"]:
        an["pontos"] = len(an["pontos"])
    print(json.dumps(r, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    sys.exit(main())
