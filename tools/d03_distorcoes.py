#!/usr/bin/env python3
"""D03 (rascunho): corrigir distorções com suavização local, âncoras, prévia e recusa.

R06: suavização laplaciana com âncoras é candidata, não garantia; rejeitar alterações que agravam a
geometria; medir inversões, área, alongamento antes/depois; prévia, desfazer e diagnóstico do que
não dá para corrigir. A P05 escolheu o ARAP (libigl) para a ferramenta de pinos; este rascunho é o
**portão** que vale para qualquer corretor (laplaciano aqui, ARAP depois) e o oráculo em Python:

1. acha os triângulos invertidos ou muito esticados da pose (régua da P05: `p05_deform.metrics`);
2. solta só os vértices a até `aneis` passos deles; o resto e as âncoras do usuário ficam parados;
3. suaviza o **deslocamento** (não a posição): pose parada continua parada e translação continua
   translação;
4. mede de novo e **só aceita se melhorou**: menos inversões, sem piorar alongamento (p95) nem área
   além da tolerância. Senão devolve a pose original (nada muda) e o motivo;
5. o que continua invertido vira diagnóstico, com os triângulos.

Uso: python tools/d03_distorcoes.py      (roda os casos do rascunho e reprova se o portão falhar)
SPDX-License-Identifier: BSD-2-Clause
"""
from __future__ import annotations

import json
import math
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
DOC = ROOT / "docs/d03/distorcoes.json"
sys.path.insert(0, str(ROOT / "tools"))
import b05_desfazer  # noqa: E402
import p05_deform  # noqa: E402


def regras(doc: dict | None = None) -> dict:
    return (doc or json.loads(DOC.read_text(encoding="utf-8")))["regras"]


def vizinhos(n: int, idx: list[int]) -> list[set[int]]:
    viz = [set() for _ in range(n)]
    for t in range(0, len(idx) - 2, 3):
        a, b, c = idx[t:t + 3]
        viz[a] |= {b, c}; viz[b] |= {a, c}; viz[c] |= {a, b}
    return viz


def triangulos_ruins(rest, idx, pos, conformal_max: float) -> list[int]:
    ruins = []
    for t in range(0, len(idx) - 2, 3):
        tri = idx[t:t + 3]
        m = p05_deform.metrics([rest[i] for i in tri], [0, 1, 2], [pos[i] for i in tri])
        if m["invertidos"] or (m["conformal_max"] is not None and m["conformal_max"] > conformal_max):
            ruins.append(t // 3)
    return ruins


def suavizar(rest, idx, pos, ancoras: set[int], r: dict) -> tuple[list, set[int]]:
    n = len(rest)
    viz = vizinhos(n, idx)
    ruins = triangulos_ruins(rest, idx, pos, r["conformal_max"])
    soltos = {i for t in ruins for i in idx[3 * t:3 * t + 3]}
    for _ in range(r["aneis"]):
        soltos |= {j for i in soltos for j in viz[i]}
    soltos -= ancoras
    off = [[p[0] - q[0], p[1] - q[1]] for p, q in zip(pos, rest)]
    for _ in range(r["iteracoes"]):
        novo = [o[:] for o in off]
        for i in soltos:
            if not viz[i]:
                continue
            mx = sum(off[j][0] for j in viz[i]) / len(viz[i])
            my = sum(off[j][1] for j in viz[i]) / len(viz[i])
            novo[i] = [off[i][0] + r["passo"] * (mx - off[i][0]), off[i][1] + r["passo"] * (my - off[i][1])]
        off = novo
    return [[q[0] + o[0], q[1] + o[1]] for q, o in zip(rest, off)], soltos


def medir(rest, idx, pos) -> dict:
    m = p05_deform.metrics(rest, idx, pos)
    return {k: m[k] for k in ("invertidos", "razao_area_total", "conformal_p95", "conformal_max")}


def portao(antes: dict, depois: dict, r: dict) -> tuple[bool, str]:
    """Inversão manda. Menos inversões: aceita, desde que nenhum triângulo passe do alongamento
    máximo (desdobrar espalha a compressão, então o p95 dos que já estavam bons pode subir). Mesmo
    número de inversões: só aceita se o alongamento e a área melhoram."""
    if depois["invertidos"] > antes["invertidos"]:
        return False, "mais triângulos invertidos"
    if depois["invertidos"] < antes["invertidos"]:
        if (depois["conformal_max"] or 0) > r["conformal_max"]:
            return False, "desdobrou, mas deixou triângulo esticado além do limite"
        return True, "menos inversões"
    if antes["conformal_p95"] and depois["conformal_p95"] and \
            depois["conformal_p95"] > antes["conformal_p95"] * (1 + r["tolerancia"]):
        return False, "alongamento (p95) piorou"
    da = abs(math.log(antes["razao_area_total"])) if antes["razao_area_total"] else None
    db = abs(math.log(depois["razao_area_total"])) if depois["razao_area_total"] else None
    if da is not None and db is not None and db > da + r["tolerancia"]:
        return False, "área total piorou"
    if (depois["conformal_p95"] or 0) >= (antes["conformal_p95"] or 0):
        return False, "nada melhorou"
    return True, "menos alongamento"


def corrigir(rest, idx, pos, ancoras: set[int] | None = None, r: dict | None = None) -> dict:
    r = r or regras()
    antes = medir(rest, idx, pos)
    cand, soltos = suavizar(rest, idx, pos, set(ancoras or ()), r)
    depois = medir(rest, idx, cand)
    ok, motivo = portao(antes, depois, r)
    final = cand if ok else pos
    restam = [t for t in triangulos_ruins(rest, idx, final, float("inf"))]
    return {"aceito": ok, "motivo": motivo, "antes": antes, "depois": depois, "soltos": len(soltos),
            "ainda_invertidos": restam, "pos": final}


# --------------------------------------------------------------------- casos do rascunho
def grade(nx: int, ny: int, passo: float = 10.0):
    v = [[x * passo, y * passo] for y in range(ny) for x in range(nx)]
    idx = []
    for y in range(ny - 1):
        for x in range(nx - 1):
            a = y * nx + x
            idx += [a, a + 1, a + nx + 1, a, a + nx + 1, a + nx]
    return v, idx


def casos() -> dict:
    out = {}
    # 1. um vértice puxado por cima do vizinho (dobra local): a suavização desfaz
    v, idx = grade(7, 7)
    pos = [p[:] for p in v]
    pos[3 * 7 + 3] = [v[3 * 7 + 3][0] + 14, v[3 * 7 + 3][1] + 3]
    borda = {i for i, p in enumerate(v) if p[0] in (0, 60) or p[1] in (0, 60)}
    out["dobra_local"] = corrigir(v, idx, pos, borda)
    # 2. pose limpa (giro rígido): nada a corrigir, o portão recusa e nada muda
    ang = math.radians(30)
    rot = [[p[0] * math.cos(ang) - p[1] * math.sin(ang), p[0] * math.sin(ang) + p[1] * math.cos(ang)] for p in v]
    out["giro_limpo"] = corrigir(v, idx, rot, borda)
    # 3. metade da peça espelhada (dobra de 180° pedida pelo usuário), âncoras nas duas pontas:
    #    não tem como desdobrar sem mexer nas âncoras: diagnóstico
    fold = [[p[0] if p[0] <= 30 else 60 - p[0], p[1]] for p in v]
    pontas = {i for i, p in enumerate(v) if p[0] in (0, 60)}
    out["dobra_180_ancorada"] = corrigir(v, idx, fold, pontas)
    # 4. o usuário arrastou a metade direita 12 px para a esquerda, mas um vértice ficou para trás
    #    e dobrou; as pontas (borda esquerda parada, borda direita arrastada) são âncoras
    moved = [[p[0] - 12, p[1]] if p[0] >= 30 else p[:] for p in v]
    moved[3 * 7 + 3] = v[3 * 7 + 3][:]            # x=30: ficou para trás (+12 em relação aos vizinhos)
    moved[3 * 7 + 2] = [v[3 * 7 + 2][0] + 2, v[3 * 7 + 2][1]]
    pontas2 = {i for i, p in enumerate(v) if p[0] in (0, 60)}
    out["metade_atrasada"] = corrigir(v, idx, moved, pontas2)
    direita = [i for i, p in enumerate(v) if p[0] == 60]
    pos4 = out["metade_atrasada"]["pos"]
    out["metade_atrasada"]["borda_direita_dx"] = sorted({round(pos4[i][0] - v[i][0], 6) for i in direita})
    for c in out.values():
        c.pop("pos")
        c["ainda_invertidos"] = len(c["ainda_invertidos"])
    return out


def conferir(doc: dict) -> list[str]:
    erros = b05_desfazer.conferir(doc)
    c = casos()
    if not (c["dobra_local"]["aceito"] and c["dobra_local"]["depois"]["invertidos"] == 0):
        erros.append("dobra_local: a suavização devia desfazer a dobra")
    if c["giro_limpo"]["aceito"]:
        erros.append("giro_limpo: o portão devia recusar (nada a melhorar)")
    if not (c["metade_atrasada"]["aceito"] and c["metade_atrasada"]["depois"]["invertidos"] == 0
            and c["metade_atrasada"]["borda_direita_dx"] == [-12.0]):
        erros.append("metade_atrasada: devia desdobrar mantendo o arrasto das âncoras")
    if c["dobra_180_ancorada"]["aceito"] and c["dobra_180_ancorada"]["depois"]["invertidos"] >= \
            c["dobra_180_ancorada"]["antes"]["invertidos"]:
        erros.append("dobra_180_ancorada: aceitou sem reduzir inversões")
    return erros


def main(argv: list[str] | None = None) -> int:
    doc = json.loads(DOC.read_text(encoding="utf-8"))
    erros = conferir(doc)
    print(json.dumps({"etapa": "D03", "lacunas": len(doc["lacunas"]), "casos": casos(), "erros": erros}, ensure_ascii=False))
    return 1 if erros else 0


if __name__ == "__main__":
    sys.exit(main())
