#!/usr/bin/env python3
"""D05 (rascunho): FK/IK com limites, alvo inalcançável e solução estável.

A P06 deixou em aberto o IK de cadeias **com limites**: o FABRIK com limites não converge e o CCD
com 50 iterações salta até 76° entre quadros no braço de 3 ossos. Este rascunho compara, nos
mesmos esqueletos e trajetórias da P06 (`tools/p06_ossos.py`), três candidatos em Python:

- `ccd`: CCD com limites, 50 iterações, partindo da pose anterior (o ponto de partida da P06);
- `dls`: mínimos quadrados amortecidos (Jacobiano 2 x n, amortecimento λ), com o passo de cada
  iteração preso aos limites (projeção), partindo da pose anterior;
- `ccd+partidas`: o `ccd` que, se não chegar a 1 px de um alvo alcançável, tenta mais duas
  partidas e fica com o melhor (em empate, o mais perto da pose anterior);
- `politica`: `ccd+partidas` com teto de giro por quadro (`passo_max_graus`), para o ao vivo.

Medidas, como na P06: alvos parados (distância acima da referência = melhor de várias partidas
com CCD longo), alvo fora do alcance (ângulo entre a cadeia e o alvo), limites, e ao vivo a 60 qps
(maior salto entre quadros e quadros acima de 30°).

Uso: python tools/d05_ik.py [--rapido]
SPDX-License-Identifier: BSD-2-Clause
"""
from __future__ import annotations

import json
import math
from pathlib import Path
import random
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tools"))
import p06_ossos as p6  # noqa: E402

DEG = math.pi / 180
PADRAO = {"iteracoes": 50, "lambda": 8.0, "passo_max_graus": 20.0}


def ponta(skel, d):
    fr = p6.fk(skel, d)
    return p6.tip(skel, fr, list(range(len(d)))), fr


def prender(skel, d):
    return [p6.clamp_limit(b, p6.wrap(x)) if b["limite"] else p6.wrap(x) for b, x in zip(skel["ossos"], d)]


def ccd(skel, alvo, d0, it=50):
    d = list(d0)
    n = len(d)
    for _ in range(it):
        for i in reversed(range(n)):
            (tx, ty), fr = ponta(skel, d)
            jx, jy, _ = fr[i]
            a1 = math.atan2(ty - jy, tx - jx)
            a2 = math.atan2(alvo[1] - jy, alvo[0] - jx)
            d[i] = d[i] + p6.wrap(a2 - a1)
            d = prender(skel, d)
        (tx, ty), _ = ponta(skel, d)
        if math.hypot(tx - alvo[0], ty - alvo[1]) < 1e-3:
            break
    return d


def dls(skel, alvo, d0, it=50, lam=8.0):
    d = list(d0)
    n = len(d)
    for _ in range(it):
        (tx, ty), fr = ponta(skel, d)
        ex, ey = alvo[0] - tx, alvo[1] - ty
        if math.hypot(ex, ey) < 1e-3:
            break
        # J[:, i] = z x (ponta - junta_i)
        J = [(-(ty - fr[i][1]), tx - fr[i][0]) for i in range(n)]
        # (J J^T + λ² I) y = e ; Δ = J^T y   (2x2)
        a = sum(c[0] * c[0] for c in J) + lam * lam
        b = sum(c[0] * c[1] for c in J)
        c_ = sum(c[1] * c[1] for c in J) + lam * lam
        det = a * c_ - b * b
        y0, y1 = (c_ * ex - b * ey) / det, (-b * ex + a * ey) / det
        delta = [c[0] * y0 + c[1] * y1 for c in J]
        m = max(abs(x) for x in delta)
        if m > 0.3:  # passo interno limitado (~17°) para não pular de bacia
            delta = [x * 0.3 / m for x in delta]
        d = prender(skel, [x + dx for x, dx in zip(d, delta)])
    return d


def ccd_partidas(skel, alvo, d0, it=50):
    """CCD da pose anterior; se não chegar a 1 px de um alvo dentro do alcance, tenta mais duas
    partidas (juntas dobradas +15° e -15°, dentro do limite) e fica com o melhor. Em empate (até
    1 px), fica com o mais perto da pose anterior: estabilidade antes de precisão."""
    cands = [ccd(skel, alvo, d0, it)]
    (tx, ty), _ = ponta(skel, cands[0])
    if math.hypot(tx - alvo[0], ty - alvo[1]) > 1.0 and math.hypot(*alvo) <= p6.reach(skel):
        for sinal in (1, -1):
            dd = prender(skel, [d0[0]] + [sinal * 15 * DEG for _ in d0[1:]])
            cands.append(ccd(skel, alvo, dd, it))
    def erro(d):
        (x, y), _ = ponta(skel, d)
        return math.hypot(x - alvo[0], y - alvo[1])
    melhor = min(erro(d) for d in cands)
    bons = [d for d in cands if erro(d) <= melhor + 1.0]
    return min(bons, key=lambda d: max(abs(p6.wrap(a - b)) for a, b in zip(d, d0)))


METODOS = {
    "ccd": lambda s, t, d0, p: ccd(s, t, d0, p["iteracoes"]),
    "dls": lambda s, t, d0, p: dls(s, t, d0, p["iteracoes"], p["lambda"]),
    "ccd+partidas": lambda s, t, d0, p: ccd_partidas(s, t, d0, p["iteracoes"]),
    "politica": lambda s, t, d0, p: com_passo(s, d0, ccd_partidas(s, t, d0, p["iteracoes"]), p["passo_max_graus"]),
}


def com_passo(skel, d0, d, passo_max):
    """Teto de giro por quadro: estável ao vivo, ao custo de chegar alguns quadros depois."""
    lim = passo_max * DEG
    return prender(skel, [a + max(-lim, min(lim, p6.wrap(b - a))) for a, b in zip(d0, d)])


def referencia(skel, alvo, partidas=8, it=300, semente=7):
    rng = random.Random(semente)
    melhor = None
    for k in range(partidas):
        if k == 0:
            d0 = p6.bent_start(skel)
        else:
            d0 = prender(skel, [rng.uniform(*(b["limite"] or (-math.pi, math.pi))) for b in skel["ossos"]])
        d = ccd(skel, alvo, d0, it)
        (tx, ty), _ = ponta(skel, d)
        e = math.hypot(tx - alvo[0], ty - alvo[1])
        melhor = e if melhor is None else min(melhor, e)
    return melhor


def parados(nome, p, rapido=False):
    skel = p6.SKELETONS[nome]
    alvos = p6.grid_targets(skel)
    if rapido:
        alvos = alvos[::4]
    out = {m: {"atingiu_1px": 0, "acima_ref_max": 0.0, "excesso_limite_max": 0.0} for m in METODOS}
    for alvo in alvos:
        ref = referencia(skel, alvo, partidas=4 if rapido else 8, it=150 if rapido else 300)
        for m, f in METODOS.items():
            if m == "politica":
                continue  # o teto por quadro só faz sentido ao vivo
            d = f(skel, alvo, p6.bent_start(skel), p)
            (tx, ty), _ = ponta(skel, d)
            acima = math.hypot(tx - alvo[0], ty - alvo[1]) - ref
            r = out[m]
            r["atingiu_1px"] += acima <= 1.0
            r["acima_ref_max"] = round(max(r["acima_ref_max"], acima), 2)
            r["excesso_limite_max"] = max(r["excesso_limite_max"], p6.limit_excess(skel, d))
    out.pop("politica")
    return {"alvos": len(alvos), **out}


def ao_vivo(nome, p, rapido=False):
    """Como na P06: o salto do primeiro quadro (pegar o alvo) não conta. O erro mediano é só nos
    trechos alcançáveis (círculo dentro e alvo parado), para ver o atraso do teto por quadro."""
    skel = p6.SKELETONS[nome]
    out = {}
    for m, f in METODOS.items():
        pior, acima30, erros = 0.0, 0, []
        for caminho, pontos in p6.live_paths(skel).items():
            if rapido:
                pontos = pontos[::2]
            d = p6.bent_start(skel)
            for k, alvo in enumerate(pontos):
                novo = f(skel, alvo, d, p)
                if k:
                    salto = max(abs(p6.wrap(a - b)) for a, b in zip(novo, d)) / DEG
                    pior = max(pior, salto)
                    acima30 += salto > 30
                d = novo
                if caminho in ("circulo", "parado") and k >= len(pontos) // 4:
                    (tx, ty), _ = ponta(skel, d)
                    erros.append(math.hypot(tx - alvo[0], ty - alvo[1]))
        erros.sort()
        out[m] = {"maior_salto_graus": round(pior, 1), "quadros_acima_30": acima30,
                  "erro_mediano_px": round(erros[len(erros) // 2], 2), "erro_p95_px": round(erros[int(len(erros) * 0.95)], 2)}
    return out


def inalcancavel(nome, p):
    """Alvo a 1,5x o alcance: a cadeia deve apontar para ele (ângulo raiz->ponta x raiz->alvo)."""
    skel = p6.SKELETONS[nome]
    r = p6.reach(skel)
    out = {}
    for m, f in METODOS.items():
        pior = 0.0
        for k in range(8):
            a = 2 * math.pi * k / 8
            alvo = [1.5 * r * math.cos(a), 1.5 * r * math.sin(a)]
            d = f(skel, alvo, p6.bent_start(skel), {**p, "passo_max_graus": 360})
            (tx, ty), _ = ponta(skel, d)
            pior = max(pior, abs(p6.wrap(math.atan2(ty, tx) - a)) / DEG)
        out[m] = round(pior, 2)
    return out


def medir(rapido=False, p=None):
    p = p or PADRAO
    res = {}
    for nome in ("braco3", "cauda6"):
        res[nome] = {"parados": parados(nome, p, rapido), "ao_vivo": ao_vivo(nome, p, rapido),
                     "inalcancavel_desvio_graus": inalcancavel(nome, p)}
    return res


def main(argv: list[str] | None = None) -> int:
    args = sys.argv[1:] if argv is None else argv
    r = medir(rapido="--rapido" in args)
    print(json.dumps({"etapa": "D05", "parametros": PADRAO, "resultado": r}, ensure_ascii=False, indent=1))
    erros = []
    for nome, x in r.items():
        for m in ("ccd", "dls", "ccd+partidas"):
            if x["parados"][m]["excesso_limite_max"] > 1e-9:
                erros.append(f"{nome}/{m}: passou do limite")
        if x["ao_vivo"]["politica"]["quadros_acima_30"]:
            erros.append(f"{nome}: a política saltou acima de 30°")
        if x["parados"]["ccd+partidas"]["atingiu_1px"] < x["parados"]["ccd"]["atingiu_1px"]:
            erros.append(f"{nome}: partidas extras pioraram o CCD")
    if erros:
        print(json.dumps({"erros": erros}, ensure_ascii=False))
    return 1 if erros else 0


if __name__ == "__main__":
    sys.exit(main())
