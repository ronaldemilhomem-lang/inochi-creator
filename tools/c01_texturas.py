#!/usr/bin/env python3
"""C01 (rascunho): classificar a troca de imagem de uma parte antes de aplicar.

A R12 pede usar diferença de proporção, contorno alfa, UV e topologia, com 5%/20% só como limites
iniciais. Este rascunho mede três coisas entre a imagem velha e a nova:

- proporcao: quanto a proporção largura/altura mudou;
- contorno: 1 - IoU das áreas não transparentes (a nova reamostrada para o tamanho da velha);
- vertices_fora: fração dos vértices da malha que caem em área transparente da imagem nova.

O maior dos três decide: até `compativel_ate` troca direto mantendo IDs e UV; até `risco_ate` pede
prévia e oferece remapear (C02); acima disso é incompatível e o rig original não é tocado.

Uso:
  python tools/c01_texturas.py check                     (lista de lacunas e limites batem com o código)
  python tools/c01_texturas.py comparar velha.png nova.png [--malha vertices.json]
     vertices.json = [[x, y], ...] em pixels da imagem velha (origem no canto de cima à esquerda)
SPDX-License-Identifier: BSD-2-Clause
"""
from __future__ import annotations

import argparse
import json
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
DOC = ROOT / "docs/c01/troca-texturas.json"
sys.path.insert(0, str(ROOT / "tools"))
import b05_desfazer  # noqa: E402

Alfa = list[list[int]]  # alfa[y][x], 0..255


def regras(doc: dict | None = None) -> dict:
    return (doc or json.loads(DOC.read_text(encoding="utf-8")))["heuristica"]


def mascara(alfa: Alfa, limiar: int) -> list[list[bool]]:
    return [[a >= limiar for a in linha] for linha in alfa]


def reamostrar(m: list[list[bool]], w: int, h: int) -> list[list[bool]]:
    hs, ws = len(m), len(m[0])
    return [[m[(y * hs) // h][(x * ws) // w] for x in range(w)] for y in range(h)]


def comparar(velha: Alfa, nova: Alfa, vertices: list[list[float]] | None = None, r: dict | None = None) -> dict:
    r = r or regras()
    hv, wv, hn, wn = len(velha), len(velha[0]), len(nova), len(nova[0])
    mv = mascara(velha, r["limiar_alfa"])
    mn = reamostrar(mascara(nova, r["limiar_alfa"]), wv, hv)
    uniao = inter = 0
    for lv, ln in zip(mv, mn):
        for a, b in zip(lv, ln):
            uniao += a or b
            inter += a and b
    medidas = {
        "proporcao": abs((wn / hn) / (wv / hv) - 1),
        "contorno": (1 - inter / uniao) if uniao else 0.0,
    }
    if vertices:
        fora = 0
        for x, y in vertices:
            xi, yi = min(max(int(x), 0), wv - 1), min(max(int(y), 0), hv - 1)
            fora += not mn[yi][xi]
        medidas["vertices_fora"] = fora / len(vertices)
    risco = max(medidas.values())
    if not any(any(l) for l in mn):
        classe, risco = "incompativel", 1.0  # imagem nova toda transparente
    elif risco <= r["compativel_ate"]:
        classe = "compativel"
    elif risco <= r["risco_ate"]:
        classe = "risco"
    else:
        classe = "incompativel"
    acao = {
        "compativel": "trocar mantendo IDs, vínculos e UV; desfazer guarda a imagem velha",
        "risco": "mostrar prévia lado a lado e oferecer remapear UV (C02) antes de aplicar",
        "incompativel": "não aplicar sem confirmação; o rig original fica intacto",
    }[classe]
    return {
        "classe": classe,
        "risco": round(risco, 4),
        "medidas": {k: round(v, 4) for k, v in medidas.items()},
        "tamanho": {"velha": [wv, hv], "nova": [wn, hn]},
        "precisa_remapear_uv": (wv, hv) != (wn, hn),
        "acao": acao,
    }


def conferir(doc: dict) -> list[str]:
    erros = b05_desfazer.conferir(doc)
    h = doc.get("heuristica", {})
    try:
        if not 0 < h["compativel_ate"] < h["risco_ate"] < 1:
            erros.append("heuristica: precisa 0 < compativel_ate < risco_ate < 1")
        if not 0 < h["limiar_alfa"] < 256:
            erros.append("heuristica: limiar_alfa fora de 1..255")
    except (KeyError, TypeError):
        erros.append("heuristica: faltam compativel_ate, risco_ate ou limiar_alfa")
    return erros


def ler_alfa(caminho: str) -> Alfa:
    from PIL import Image  # só para o comando comparar
    img = Image.open(caminho).convert("RGBA")
    w, h = img.size
    canal = img.getchannel("A")
    a = list(canal.get_flattened_data() if hasattr(canal, "get_flattened_data") else canal.getdata())
    return [a[y * w:(y + 1) * w] for y in range(h)]


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    sub = ap.add_subparsers(dest="cmd", required=True)
    sub.add_parser("check")
    c = sub.add_parser("comparar")
    c.add_argument("velha"); c.add_argument("nova"); c.add_argument("--malha")
    a = ap.parse_args(argv)
    if a.cmd == "check":
        doc = json.loads(DOC.read_text(encoding="utf-8"))
        erros = conferir(doc)
        alta = sum(g["prioridade"] == "alta" for g in doc["lacunas"])
        print(json.dumps({"etapa": "C01", "lacunas": len(doc["lacunas"]), "alta": alta, "erros": erros}, ensure_ascii=False))
        return 1 if erros else 0
    verts = json.loads(Path(a.malha).read_text(encoding="utf-8")) if a.malha else None
    print(json.dumps(comparar(ler_alfa(a.velha), ler_alfa(a.nova), verts), ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    sys.exit(main())
