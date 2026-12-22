#!/usr/bin/env python3
"""C05 (rascunho): densidade adaptativa dos pontos internos da malha, com limite de vértices.

A P04 usa pontos internos numa grade fixa de 32 px. A C05 pede mais detalhe nos olhos, na boca e
nas bordas, e um limite de vértices. Este rascunho define a regra e mede o efeito:

- **detalhe da imagem**: diferença de brilho entre vizinhos dentro da peça (traço, íris, dentes),
  espalhada por uma caixa; onde há detalhe, o espaçamento cai até `espacamento_min`;
- **nome da peça**: olho, boca, íris, cílio, sobrancelha, lábio (pt/en/ja romanizado) multiplicam o
  espaçamento por `fator_nome` (a peça inteira fica mais densa);
- **borda**: nenhum ponto interno a menos de metade do espaçamento local da borda (o contorno da
  C03/C04 já tem pontos lá; ponto colado na borda gera triângulo fino);
- **limite**: se passar de `limite_vertices`, todo o campo é afrouxado (x sqrt(n/limite)) e a
  amostragem é refeita; nunca corta pontos de uma região só.

Amostragem: varredura determinística (sem sorteio) num passo de metade do espaçamento mínimo;
aceita o ponto se não houver outro mais perto que o espaçamento local.

Uso:
  python tools/c05_densidade.py check
  python tools/c05_densidade.py pontos img.png [--nome "Olho esquerdo"] [--limite 400]
SPDX-License-Identifier: BSD-2-Clause
"""
from __future__ import annotations

import argparse
from collections import deque
import json
import math
from pathlib import Path
import re
import sys

ROOT = Path(__file__).resolve().parents[1]
DOC = ROOT / "docs/c05/densidade.json"
sys.path.insert(0, str(ROOT / "tools"))
import b05_desfazer  # noqa: E402

RGBA = list[list[tuple[int, int, int, int]]]


def regras(doc: dict | None = None) -> dict:
    return (doc or json.loads(DOC.read_text(encoding="utf-8")))["regras"]


def distancia_borda(m: list[list[bool]]) -> list[list[float]]:
    """Distância aproximada (chanfro 1/√2) de cada pixel opaco até o transparente ou a margem."""
    h, w = len(m), len(m[0])
    inf = float("inf")
    d = [[0.0 if not m[y][x] else inf for x in range(w)] for y in range(h)]
    for y in range(h):
        for x in range(w):
            if m[y][x] and (x in (0, w - 1) or y in (0, h - 1)):
                d[y][x] = 1.0
    r2 = math.sqrt(2)
    for passo in ((1, ((-1, 0, 1), (0, -1, 1), (-1, -1, r2), (1, -1, r2))),
                  (-1, ((1, 0, 1), (0, 1, 1), (1, 1, r2), (-1, 1, r2)))):
        sent, viz = passo
        ys = range(h) if sent == 1 else range(h - 1, -1, -1)
        xs = list(range(w)) if sent == 1 else list(range(w - 1, -1, -1))
        for y in ys:
            for x in xs:
                if d[y][x] == 0:
                    continue
                for dx, dy, c in viz:
                    nx, ny = x + dx, y + dy
                    if 0 <= nx < w and 0 <= ny < h and d[ny][nx] + c < d[y][x]:
                        d[y][x] = d[ny][nx] + c
    return d


def detalhe(img: RGBA, m, raio: int) -> list[list[float]]:
    """0..1: maior diferença de brilho com o vizinho, dentro da peça, espalhada numa caixa."""
    h, w = len(img), len(img[0])
    lum = [[(0.299 * p[0] + 0.587 * p[1] + 0.114 * p[2]) for p in linha] for linha in img]
    g = [[0.0] * w for _ in range(h)]
    for y in range(h):
        for x in range(w):
            if not m[y][x]:
                continue
            v = 0.0
            if x + 1 < w and m[y][x + 1]:
                v = max(v, abs(lum[y][x + 1] - lum[y][x]))
            if y + 1 < h and m[y + 1][x]:
                v = max(v, abs(lum[y + 1][x] - lum[y][x]))
            g[y][x] = min(1.0, v / 64)  # 64 níveis de brilho já contam como traço forte
    # máximo numa caixa (separável): o traço "puxa" a densidade em volta dele
    lin = [[max(linha[max(0, x - raio):x + raio + 1]) for x in range(w)] for linha in g]
    return [[max(lin[yy][x] for yy in range(max(0, y - raio), min(h, y + raio + 1))) for x in range(w)]
            for y in range(h)]


def fator_do_nome(nome: str | None, r: dict) -> float:
    if nome and re.search(r["nomes_detalhe"], nome, re.IGNORECASE):
        return r["fator_nome"]
    return 1.0


def amostrar(m, dist, campo, smin) -> list[tuple[float, float]]:
    h, w = len(m), len(m[0])
    passo = max(1, int(smin / 2))
    cel = max(1.0, smin)
    grade: dict[tuple[int, int], list[tuple[float, float, float]]] = {}
    pts = []
    for y in range(passo // 2, h, passo):
        for x in range(passo // 2, w, passo):
            if not m[y][x]:
                continue
            s = campo[y][x]
            if dist[y][x] < s / 2:
                continue
            px, py = x + 0.5, y + 0.5
            cx, cy = int(px / cel), int(py / cel)
            alcance = int(math.ceil(s / cel))
            perto = False
            for gy in range(cy - alcance, cy + alcance + 1):
                for gx in range(cx - alcance, cx + alcance + 1):
                    for qx, qy, qs in grade.get((gx, gy), ()):
                        if (qx - px) ** 2 + (qy - py) ** 2 < min(s, qs) ** 2:
                            perto = True
                            break
                    if perto:
                        break
                if perto:
                    break
            if perto:
                continue
            grade.setdefault((cx, cy), []).append((px, py, s))
            pts.append((px, py))
    return pts


def pontos(img: RGBA, nome: str | None = None, limite: int | None = None, r: dict | None = None) -> dict:
    r = r or regras()
    limite = limite or r["limite_vertices"]
    m = [[p[3] >= r["limiar_alfa"] for p in linha] for linha in img]
    dist = distancia_borda(m)
    base, smin = r["espacamento_px"], r["espacamento_min_px"]
    det = detalhe(img, m, int(smin))
    fn = fator_do_nome(nome, r)
    folga, tentativas = 1.0, 0
    while True:
        tentativas += 1
        campo = [[max(smin, base / (1 + r["ganho_detalhe"] * d)) * fn * folga for d in linha] for linha in det]
        pts = amostrar(m, dist, campo, smin * fn * folga)
        if len(pts) <= limite or tentativas >= 8:
            break
        folga *= math.sqrt(len(pts) / limite) * 1.02
    em_detalhe = sum(det[int(y)][int(x)] >= 0.5 for x, y in pts)
    return {
        "pontos": len(pts),
        "em_detalhe": em_detalhe,
        "fator_nome": fn,
        "folga_limite": round(folga, 4),
        "tentativas": tentativas,
        "dentro_do_limite": len(pts) <= limite,
        "xy": [[round(x, 2), round(y, 2)] for x, y in pts],
    }


def conferir(doc: dict) -> list[str]:
    erros = b05_desfazer.conferir(doc)
    r = doc.get("regras", {})
    try:
        if not 0 < r["espacamento_min_px"] <= r["espacamento_px"]:
            erros.append("regras: precisa 0 < espacamento_min_px <= espacamento_px")
        if not 0 < r["fator_nome"] <= 1:
            erros.append("regras: fator_nome fora de (0, 1]")
        if not 0 < r["limite_vertices"] <= 65535:
            erros.append("regras: limite_vertices precisa caber no índice de 16 bits do formato")
        re.compile(r["nomes_detalhe"])
    except (KeyError, TypeError, re.error) as e:
        erros.append(f"regras: {e}")
    return erros


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    sub = ap.add_subparsers(dest="cmd", required=True)
    sub.add_parser("check")
    p = sub.add_parser("pontos")
    p.add_argument("imagem"); p.add_argument("--nome"); p.add_argument("--limite", type=int)
    a = ap.parse_args(argv)
    if a.cmd == "check":
        doc = json.loads(DOC.read_text(encoding="utf-8"))
        erros = conferir(doc)
        alta = sum(g["prioridade"] == "alta" for g in doc["lacunas"])
        print(json.dumps({"etapa": "C05", "lacunas": len(doc["lacunas"]), "alta": alta, "erros": erros}, ensure_ascii=False))
        return 1 if erros else 0
    from PIL import Image
    im = Image.open(a.imagem).convert("RGBA")
    w, h = im.size
    px = list(im.get_flattened_data() if hasattr(im, "get_flattened_data") else im.getdata())
    img = [px[y * w:(y + 1) * w] for y in range(h)]
    r = pontos(img, a.nome, a.limite)
    r.pop("xy")
    print(json.dumps(r, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    sys.exit(main())
