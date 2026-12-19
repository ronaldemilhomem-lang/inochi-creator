#!/usr/bin/env python3
"""D02 (rascunho): espelhar deformações entre pares (olho E -> olho D) com eixo e tolerância.

O editor já tem pares de espelho (janela "Flip pairs") e copia deformações entre eles, mas espelha
sempre em torno da origem local de cada peça (x -> -x). R07 pede: eixo definido pelo usuário, pares
por nome, coordenadas normalizadas pela caixa de cada peça em personagens assimétricos, e listar
(não espelhar) peças sem par. Aceite: olho esquerdo espelhado para o direito difere <= 2 px.

Este arquivo é o oráculo da regra:
- `transferir`: leva a deformação da peça de origem para a de destino como o editor faz (cada
  vértice do destino é achado num triângulo da origem e segue esse triângulo), mas em três
  referenciais: `origem` (o de hoje), `caixa` (caixa de cada peça normalizada, R07) e `eixo`
  (eixo vertical escolhido pelo usuário, em coordenadas do modelo);
- vértice do destino que cai fora da malha de origem é contado (hoje o editor usa o triângulo mais
  perto sem avisar);
- `parear`: pares pelo papel e lado da D01; o que sobra vai para a lista "sem par".

Uso: python tools/d02_espelhar.py check     (o caso de teste do aceite passa)
SPDX-License-Identifier: BSD-2-Clause
"""
from __future__ import annotations

import json
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
DOC = ROOT / "docs/d02/espelhar.json"
sys.path.insert(0, str(ROOT / "tools"))
import b05_desfazer  # noqa: E402
import d01_associar  # noqa: E402

V = list[list[float]]


def caixa(v: V):
    xs, ys = [p[0] for p in v], [p[1] for p in v]
    return min(xs), min(ys), max(xs), max(ys)


def _bary(p, a, b, c):
    d = (b[1] - c[1]) * (a[0] - c[0]) + (c[0] - b[0]) * (a[1] - c[1])
    if abs(d) < 1e-12:
        return None
    l1 = ((b[1] - c[1]) * (p[0] - c[0]) + (c[0] - b[0]) * (p[1] - c[1])) / d
    l2 = ((c[1] - a[1]) * (p[0] - c[0]) + (a[0] - c[0]) * (p[1] - c[1])) / d
    return l1, l2, 1 - l1 - l2


def _achar(p, v, tris):
    """Triângulo que contém p (tolerância pequena); senão o de vértice mais perto (como o editor)."""
    for t in range(0, len(tris), 3):
        a, b, c = tris[t:t + 3]
        w = _bary(p, v[a], v[b], v[c])
        if w and min(w) >= -1e-9:
            return (a, b, c), w, True
    best, dmin = None, None
    for t in range(0, len(tris), 3):
        tri = tris[t:t + 3]
        d = min((p[0] - v[i][0]) ** 2 + (p[1] - v[i][1]) ** 2 for i in tri)
        if dmin is None or d < dmin:
            best, dmin = tuple(tri), d
    return best, _bary(p, *(v[i] for i in best)), False


def transferir(orig_v: V, orig_t: list[int], orig_off: V, dest_v: V, modo: str = "caixa",
               orig_pos=(0.0, 0.0), dest_pos=(0.0, 0.0), eixo_x: float = 0.0) -> dict:
    """Vértices em coordenadas locais de cada peça; *_pos = posição da peça no modelo."""
    ob, db = caixa(orig_v), caixa(dest_v)
    sx = (ob[2] - ob[0]) / ((db[2] - db[0]) or 1)
    sy = (ob[3] - ob[1]) / ((db[3] - db[1]) or 1)

    def para_origem(p):
        if modo == "origem":          # o editor hoje: x -> -x em volta da origem local
            return [-p[0], p[1]], (-1.0, 1.0)
        if modo == "caixa":           # caixa do destino espelhada sobre a caixa da origem
            u = (p[0] - db[0]) / ((db[2] - db[0]) or 1)
            v = (p[1] - db[1]) / ((db[3] - db[1]) or 1)
            return [ob[2] - u * (ob[2] - ob[0]), ob[1] + v * (ob[3] - ob[1])], (-sx, sy)
        if modo == "eixo":            # eixo vertical do modelo escolhido pelo usuário
            mx = p[0] + dest_pos[0]
            return [2 * eixo_x - mx - orig_pos[0], p[1] + dest_pos[1] - orig_pos[1]], (-1.0, 1.0)
        raise ValueError(modo)

    def volta(d, esc):  # deslocamento no referencial da origem -> no do destino
        return [d[0] / esc[0], d[1] / esc[1]]

    offs, fora = [], 0
    for p in dest_v:
        q, esc = para_origem(p)
        tri, w, dentro = _achar(q, orig_v, orig_t)
        fora += not dentro
        d = [sum(w[k] * orig_off[tri[k]][j] for k in range(3)) for j in (0, 1)]
        offs.append(volta(d, esc))
    return {"offsets": offs, "fora_da_malha": fora}


def erro_max(a: V, b: V) -> float:
    return max(((x[0] - y[0]) ** 2 + (x[1] - y[1]) ** 2) ** 0.5 for x, y in zip(a, b))


def parear(camadas: list[dict]) -> dict:
    """camadas: {nome, centro_x, largura}. Pares = mesmo papel, lados opostos, um de cada."""
    grupos: dict[str, dict[str, list[str]]] = {}
    sem_par, centrais = [], []
    for c in camadas:
        r = d01_associar.associar(c["nome"], c.get("centro_x"), c.get("largura"))
        if r["papel"] is None:
            sem_par.append({"nome": c["nome"], "motivo": "papel desconhecido"})
        elif r["lado"] is None:
            centrais.append(c["nome"])
        else:
            grupos.setdefault(r["papel"], {"esq": [], "dir": []})[r["lado"]].append(c["nome"])
    pares = []
    for papel, g in sorted(grupos.items()):
        if len(g["esq"]) == 1 and len(g["dir"]) == 1:
            pares.append({"papel": papel, "esq": g["esq"][0], "dir": g["dir"][0]})
        else:
            for n in g["esq"] + g["dir"]:
                sem_par.append({"nome": n, "motivo": f"{papel}: {len(g['esq'])} esq x {len(g['dir'])} dir"})
    return {"pares": pares, "sem_par": sem_par, "centrais": centrais}


def caso_aceite() -> dict:
    """Olho esquerdo e direito do mesmo desenho, mas o direito 20% maior e com a origem fora do
    centro (comum em PSD de artista). Deformação: piscar (metade de cima desce)."""
    esq = [[x, y] for y in (0, 10, 20) for x in (0, 15, 30)]       # 3x3, origem no canto
    tris = []
    for j in range(2):
        for i in range(2):
            a = j * 3 + i
            tris += [a, a + 1, a + 4, a, a + 4, a + 3]
    off = [[0.0, (10.0 if p[1] == 0 else 5.0 if p[1] == 10 else 0.0)] for p in esq]
    # direito: espelhado, 1,2x, origem deslocada (-7, 3)
    dir_ = [[-(p[0] * 1.2) - 7, p[1] * 1.2 + 3] for p in esq]
    esperado = [[0.0, o[1] * 1.2] for o in off]                      # mesma piscada, na escala dele
    out = {}
    for modo in ("origem", "caixa"):
        r = transferir(esq, tris, off, dir_, modo)
        out[modo] = {"erro_max_px": round(erro_max(r["offsets"], esperado), 3), "fora_da_malha": r["fora_da_malha"]}
    return out


def conferir(doc: dict) -> list[str]:
    erros = b05_desfazer.conferir(doc)
    lim = doc.get("aceite_px", 2)
    r = caso_aceite()
    if r["caixa"]["erro_max_px"] > lim:
        erros.append(f"modo caixa erra {r['caixa']['erro_max_px']} px no caso do aceite (limite {lim})")
    return erros


def main(argv: list[str] | None = None) -> int:
    doc = json.loads(DOC.read_text(encoding="utf-8"))
    erros = conferir(doc)
    print(json.dumps({"etapa": "D02", "lacunas": len(doc["lacunas"]), "caso_aceite": caso_aceite(), "erros": erros},
                     ensure_ascii=False))
    return 1 if erros else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
