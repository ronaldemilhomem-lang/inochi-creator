#!/usr/bin/env python3
"""C04 (rascunho): a malha do CDT sobrevive ao modelo de malha do editor?

O editor não guarda triângulos: o `IncMesh` guarda só vértices e ligações (arestas). Ao aplicar, o
`mExport` refaz os triângulos procurando três vértices ligados entre si. Por isso uma malha válida
pode voltar diferente:

- **triângulo fantasma**: três arestas que fecham um triângulo sem ser face da malha (em volta de um
  buraco triangular, ou um triângulo grande com vértices dentro) viram um triângulo a mais, por
  cima dos outros;
- **face perdida**: nenhum caso conhecido, mas o conferidor também conta.

Este arquivo simula a ida e volta (faces -> arestas -> todos os triângulos fechados) e conta os dois.
Ele dá o limite de cima: o `mExport` pega no máximo os triângulos fechados que encontra, mas o filtro
dele que deveria recusar triângulos que se cruzam não funciona (ver lacuna `filtro-intersecao`).

Uso:
  python tools/c04_triangulacao.py check
  python tools/c04_triangulacao.py ida-e-volta malha.json [...]   (JSON do harness da P04: indices)
SPDX-License-Identifier: BSD-2-Clause
"""
from __future__ import annotations

import argparse
import json
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
DOC = ROOT / "docs/c04/triangulacao.json"
sys.path.insert(0, str(ROOT / "tools"))
import b05_desfazer  # noqa: E402


def faces(indices: list[int]) -> set[frozenset]:
    return {frozenset(indices[i:i + 3]) for i in range(0, len(indices) - 2, 3)}


def triangulos_fechados(indices: list[int]) -> set[frozenset]:
    """Todos os trios de vértices ligados dois a dois pelas arestas das faces."""
    viz: dict[int, set[int]] = {}
    for i in range(0, len(indices) - 2, 3):
        a, b, c = indices[i:i + 3]
        for p, q in ((a, b), (b, c), (c, a)):
            viz.setdefault(p, set()).add(q)
            viz.setdefault(q, set()).add(p)
    tri = set()
    for a, va in viz.items():
        for b in va:
            if b <= a:
                continue
            for c in va & viz[b]:
                if c > b:
                    tri.add(frozenset((a, b, c)))
    return tri


def ida_e_volta(indices: list[int]) -> dict:
    f, t = faces(indices), triangulos_fechados(indices)
    fantasmas = sorted(sorted(x) for x in t - f)
    return {"faces": len(f), "triangulos_fechados": len(t), "fantasmas": len(fantasmas),
            "perdidas": len(f - t), "exemplos_fantasma": fantasmas[:5]}


def conferir(doc: dict) -> list[str]:
    erros = b05_desfazer.conferir(doc)
    if not doc.get("aceite"):
        erros.append("sem aceite")
    return erros


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    sub = ap.add_subparsers(dest="cmd", required=True)
    sub.add_parser("check")
    r = sub.add_parser("ida-e-volta")
    r.add_argument("malhas", nargs="+")
    a = ap.parse_args(argv)
    if a.cmd == "check":
        doc = json.loads(DOC.read_text(encoding="utf-8"))
        erros = conferir(doc)
        alta = sum(g["prioridade"] == "alta" for g in doc["lacunas"])
        print(json.dumps({"etapa": "C04", "lacunas": len(doc["lacunas"]), "alta": alta, "erros": erros}, ensure_ascii=False))
        return 1 if erros else 0
    falhou = False
    for caminho in a.malhas:
        m = json.loads(Path(caminho).read_text(encoding="utf-8"))
        res = ida_e_volta(m["indices"])
        print(json.dumps({"arquivo": Path(caminho).name, **res}, ensure_ascii=False))
        falhou |= bool(res["fantasmas"] or res["perdidas"])
    return 1 if falhou else 0


if __name__ == "__main__":
    sys.exit(main())
